"""
v3 System Tray Icon - Modern CustomTkinter/pystray integration.
Placeholder implementation for Phase 0.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

try:
    import pystray
    from PIL import Image, ImageDraw
    HAS_PYSTRAY = True
except ImportError:
    HAS_PYSTRAY = False
    pystray = None
    Image = None
    ImageDraw = None

from ..config import get_settings_manager
from .i18n import _

logger = logging.getLogger(__name__)


class TrayStateV3(Enum):
    """Tray icon states."""
    ARMED = "armed"        # Earphones connected, monitoring active (green)
    STANDBY = "standby"    # Waiting for earphones (gray)
    MUTED = "muted"        # Speakers muted due to disconnect (red)
    ERROR = "error"        # Error state (orange)


@dataclass
class TrayMenuItem:
    """Menu item configuration."""
    text: str
    action: Callable
    enabled: Callable[[], bool] | None = None
    checked: Callable[[], bool] | None = None


class TrayIconV3:
    """
    System tray icon with dynamic state icons and context menu.
    Runs in a separate thread to avoid blocking the main GUI.
    """

    _instance: TrayIconV3 | None = None

    def __new__(cls, *args, **kwargs) -> TrayIconV3:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(
        self,
        on_show_dashboard: Callable | None = None,
        on_hide_dashboard: Callable | None = None,
        on_toggle_mute: Callable | None = None,
        on_open_settings: Callable | None = None,
        on_toggle_autostart: Callable | None = None,
        on_exit: Callable | None = None,
        on_show_battery: Callable | None = None,
    ) -> None:
        if self._initialized:
            return
        self._initialized = True

        if not HAS_PYSTRAY:
            logger.warning("pystray not available, tray icon disabled")
            self._icon = None
            self._thread = None
            return

        self._callbacks = {
            "show_dashboard": on_show_dashboard,
            "hide_dashboard": on_hide_dashboard,
            "toggle_mute": on_toggle_mute,
            "open_settings": on_open_settings,
            "toggle_autostart": on_toggle_autostart,
            "exit": on_exit,
            "show_battery": on_show_battery,
        }

        self._state = TrayStateV3.STANDBY
        self._dashboard_visible = False
        self._muted = False
        self._auto_start = get_settings_manager().get("auto_start", False)

        self._icons: dict[TrayStateV3, Image.Image] = {}
        self._create_icons()

        self._menu_items: list[TrayMenuItem] = []
        self._build_menu()

        self._icon = pystray.Icon(
            "AudioAutoMuteV3",
            self._icons[TrayStateV3.STANDBY],
            "Audio Auto-Mute Guardian v3",
            menu=self._menu,
        )

        self._thread = None
        self._running = False

    def _create_icons(self) -> None:
        """Create tray icons for each state."""
        size = (64, 64)
        colors = {
            TrayStateV3.ARMED: ("#4ec9b0", "#3a9d8a"),
            TrayStateV3.STANDBY: ("#888888", "#666666"),
            TrayStateV3.MUTED: ("#f44747", "#cc3333"),
            TrayStateV3.ERROR: ("#ce9178", "#b87a60"),
        }

        for state, (primary, secondary) in colors.items():
            img = Image.new("RGBA", size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)

            center = (32, 32)
            radius = 28

            # Draw outer circle
            draw.ellipse(
                [center[0] - radius, center[1] - radius,
                 center[0] + radius, center[1] + radius],
                fill=primary, outline=secondary, width=3
            )

            # Draw speaker icon
            self._draw_speaker(draw, center, state)

            # Draw state indicator
            if state == TrayStateV3.ARMED:
                draw.ellipse([50, 50, 62, 62], fill="#4ec9b0", outline="#3a9d8a", width=2)
            elif state == TrayStateV3.MUTED:
                draw.line([50, 50, 62, 62], fill="white", width=4)
                draw.line([62, 50, 50, 62], fill="white", width=4)
            elif state == TrayStateV3.ERROR:
                draw.text((54, 50), "!", fill="white", anchor="mm")

            self._icons[state] = img

    def _draw_speaker(self, draw: ImageDraw.ImageDraw, center: tuple, state: TrayStateV3) -> None:
        """Draw a speaker icon."""
        cx, cy = center
        color = "white"

        # Speaker body
        draw.polygon([
            (cx - 15, cy - 10),
            (cx - 5, cy - 10),
            (cx + 5, cy - 18),
            (cx + 5, cy + 18),
            (cx - 5, cy + 10),
            (cx - 15, cy + 10),
        ], fill=color)

        # Sound waves
        if state == TrayStateV3.ARMED:
            for i, offset in enumerate([0, 6, 12]):
                draw.arc(
                    [cx + 10 + offset, cy - 18 - offset, cx + 28 + offset, cy + 18 + offset],
                    -60, 60, fill=color, width=3
                )
        elif state == TrayStateV3.MUTED:
            draw.line([cx + 10, cy - 18, cx + 28, cy + 18], fill=color, width=4)
        elif state == TrayStateV3.STANDBY:
            for i, offset in enumerate([0, 6]):
                draw.arc(
                    [cx + 10 + offset, cy - 14 - offset, cx + 22 + offset, cy + 14 + offset],
                    -60, 60, fill=color, width=2
                )

    def _build_menu(self) -> None:
        """Build the right-click context menu."""
        if not HAS_PYSTRAY:
            return

        self._menu_items = [
            TrayMenuItem(_("Show Dashboard"), self._on_show_dashboard, lambda: not self._dashboard_visible, None),
            TrayMenuItem(_("Hide Dashboard"), self._on_hide_dashboard, lambda: self._dashboard_visible, None),
            TrayMenuItem("SEPARATOR", None, None, None),
            TrayMenuItem(_("Mute Speakers"), self._on_toggle_mute, None, lambda: self._muted),
            TrayMenuItem(_("Show Battery"), self._on_show_battery, None, None),
            TrayMenuItem("SEPARATOR", None, None, None),
            TrayMenuItem(_("Settings"), self._on_open_settings, None, None),
            TrayMenuItem(_("Auto-start on Login"), self._on_toggle_autostart, None, lambda: self._auto_start),
            TrayMenuItem("SEPARATOR", None, None, None),
            TrayMenuItem(_("Exit"), self._on_exit, None, None),
        ]

        self._menu = self._create_pystray_menu()

    def _create_pystray_menu(self) -> pystray.Menu:
        """Create pystray menu from menu items."""
        items = []
        for item in self._menu_items:
            if item.text == "SEPARATOR":
                items.append(pystray.Menu.SEPARATOR)
            else:
                items.append(pystray.MenuItem(
                    item.text,
                    item.action,
                    enabled=item.enabled,
                    checked=item.checked
                ))
        return pystray.Menu(*items)

    def _rebuild_menu(self) -> None:
        """Rebuild menu with current state."""
        self._build_menu()
        if self._icon:
            self._icon.menu = self._menu

    def _on_show_dashboard(self, icon=None, item=None) -> None:
        if self._callbacks["show_dashboard"]:
            self._dashboard_visible = True
            self._callbacks["show_dashboard"]()
            self._rebuild_menu()

    def _on_hide_dashboard(self, icon=None, item=None) -> None:
        if self._callbacks["hide_dashboard"]:
            self._dashboard_visible = False
            self._callbacks["hide_dashboard"]()
            self._rebuild_menu()

    def _on_toggle_mute(self, icon=None, item=None) -> None:
        if self._callbacks["toggle_mute"]:
            self._muted = not self._muted
            self._callbacks["toggle_mute"](self._muted)
            self._rebuild_menu()

    def _on_show_battery(self, icon=None, item=None) -> None:
        if self._callbacks["show_battery"]:
            self._callbacks["show_battery"]()

    def _on_open_settings(self, icon=None, item=None) -> None:
        if self._callbacks["open_settings"]:
            self._callbacks["open_settings"]()

    def _on_toggle_autostart(self, icon=None, item=None) -> None:
        if self._callbacks["toggle_autostart"]:
            self._auto_start = not self._auto_start
            self._callbacks["toggle_autostart"](self._auto_start)
            self._rebuild_menu()

    def _on_exit(self, icon=None, item=None) -> None:
        if self._callbacks["exit"]:
            self._callbacks["exit"]()

    def set_state(self, state: TrayStateV3) -> None:
        """Update tray icon state."""
        self._state = state
        if self._icon and state in self._icons:
            self._icon.icon = self._icons[state]
            tooltips = {
                TrayStateV3.ARMED: _("Audio Auto-Mute Guardian - Armed (Earphones connected)"),
                TrayStateV3.STANDBY: _("Audio Auto-Mute Guardian - Standby (Waiting for earphones)"),
                TrayStateV3.MUTED: _("Audio Auto-Mute Guardian - Muted (Speakers muted)"),
                TrayStateV3.ERROR: _("Audio Auto-Mute Guardian - Error"),
            }
            self._icon.title = tooltips.get(state, "Audio Auto-Mute Guardian v3")

    def set_muted(self, muted: bool) -> None:
        """Update mute state."""
        self._muted = muted
        if muted:
            self.set_state(TrayStateV3.MUTED)
        else:
            pass
        self._rebuild_menu()

    def set_earphone_connected(self, connected: bool) -> None:
        """Update earphone connection state."""
        if connected and not self._muted:
            self.set_state(TrayStateV3.ARMED)
        elif not connected and not self._muted:
            self.set_state(TrayStateV3.STANDBY)
        self._rebuild_menu()

    def set_dashboard_visible(self, visible: bool) -> None:
        self._dashboard_visible = visible
        self._rebuild_menu()

    def set_auto_start(self, enabled: bool) -> None:
        self._auto_start = enabled
        self._rebuild_menu()

    def run(self) -> None:
        """Start the tray icon in a background thread."""
        if not HAS_PYSTRAY or not self._icon:
            return

        self._running = True
        self._thread = threading.Thread(target=self._run_icon, daemon=True)
        self._thread.start()
        logger.info("System tray icon started")

    def _run_icon(self) -> None:
        try:
            self._icon.run()
        except Exception as e:
            logger.error("Tray icon error: %s", e)
        finally:
            self._running = False

    def stop(self) -> None:
        """Stop the tray icon."""
        if self._icon:
            try:
                self._icon.stop()
            except Exception as e:
                logger.debug("Tray stop error: %s", e)
        self._running = False
        logger.info("System tray icon stopped")

    def is_running(self) -> bool:
        return self._running


def create_tray_icon(**callbacks) -> TrayIconV3:
    """Factory function to create tray icon."""
    return TrayIconV3(**callbacks)
