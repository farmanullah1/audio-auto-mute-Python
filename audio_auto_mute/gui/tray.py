"""
System tray icon for Audio Auto-Mute Guardian.
Provides persistent tray presence with state indication and right-click menu.
"""
import logging
import threading
from enum import Enum
from typing import Callable, Optional, Dict, Any
from dataclasses import dataclass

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

logger = logging.getLogger(__name__)


class TrayState(Enum):
    """Tray icon states."""
    ARMED = "armed"        # Earphones connected, monitoring active (green)
    STANDBY = "standby"    # Waiting for earphones (gray)
    MUTED = "muted"        # Speakers muted due to disconnect (red)
    ERROR = "error"        # Error state (orange)



class TrayIcon:
    """
    System tray icon with dynamic state icons and context menu.
    Runs in a separate thread to avoid blocking the main GUI.
    """

    _instance: Optional["TrayIcon"] = None

    def __new__(cls, *args, **kwargs) -> "TrayIcon":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(
        self,
        on_show_dashboard: Optional[Callable] = None,
        on_hide_dashboard: Optional[Callable] = None,
        on_toggle_mute: Optional[Callable] = None,
        on_open_settings: Optional[Callable] = None,
        on_toggle_autostart: Optional[Callable] = None,
        on_exit: Optional[Callable] = None,
        on_show_battery: Optional[Callable] = None,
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

        self._state = TrayState.STANDBY
        self._dashboard_visible = False
        self._muted = False
        self._auto_start = get_settings_manager().get("auto_start", False)

        self._icons: Dict[TrayState, Image.Image] = {}
        self._create_icons()

        self._menu_items: list = []
        self._build_menu()

        self._icon = pystray.Icon(
            "AudioAutoMute",
            self._icons[TrayState.STANDBY],
            "Audio Auto-Mute Guardian",
            menu=self._menu,
        )

        self._thread = None
        self._running = False

    def _create_icons(self) -> None:
        """Create tray icons for each state."""
        size = (64, 64)
        colors = {
            TrayState.ARMED: ("#4ec9b0", "#3a9d8a"),      # Green
            TrayState.STANDBY: ("#888888", "#666666"),    # Gray
            TrayState.MUTED: ("#f44747", "#cc3333"),      # Red
            TrayState.ERROR: ("#ce9178", "#b87a60"),      # Orange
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
            if state == TrayState.ARMED:
                draw.ellipse([50, 50, 62, 62], fill="#4ec9b0", outline="#3a9d8a", width=2)
            elif state == TrayState.MUTED:
                draw.line([50, 50, 62, 62], fill="white", width=4)
                draw.line([62, 50, 50, 62], fill="white", width=4)
            elif state == TrayState.ERROR:
                draw.text((54, 50), "!", fill="white", anchor="mm")

            self._icons[state] = img

    def _draw_speaker(self, draw: ImageDraw.ImageDraw, center: tuple, state: TrayState) -> None:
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
        if state == TrayState.ARMED:
            for i, offset in enumerate([0, 6, 12]):
                draw.arc(
                    [cx + 10 + offset, cy - 18 - offset, cx + 28 + offset, cy + 18 + offset],
                    -60, 60, fill=color, width=3
                )
        elif state == TrayState.MUTED:
            # Crossed speaker
            draw.line([cx + 10, cy - 18, cx + 28, cy + 18], fill=color, width=4)
        elif state == TrayState.STANDBY:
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
            ("Show Dashboard", self._on_show_dashboard, lambda _: not self._dashboard_visible, None, False),
            ("Hide Dashboard", self._on_hide_dashboard, lambda _: self._dashboard_visible, None, False),
            ("SEPARATOR", None, None, None, False),
            ("Mute Speakers", self._on_toggle_mute, None, lambda _: self._muted, False),
            ("Show Battery", self._on_show_battery, None, None, False),
            ("SEPARATOR", None, None, None, False),
            ("Settings", self._on_open_settings, None, None, False),
            ("Auto-start on Login", self._on_toggle_autostart, None, lambda _: self._auto_start, False),
            ("SEPARATOR", None, None, None, False),
            ("Exit", self._on_exit, None, None, False),
        ]

        self._menu = pystray.Menu(*[
            pystray.MenuItem(text, action, enabled=enabled, checked=checked)
            if text != "SEPARATOR"
            else pystray.Menu.SEPARATOR
            for text, action, enabled, checked, _ in self._menu_items
        ])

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

    def set_state(self, state: TrayState) -> None:
        """Update tray icon state."""
        self._state = state
        if self._icon and state in self._icons:
            self._icon.icon = self._icons[state]
            # Update tooltip
            tooltips = {
                TrayState.ARMED: "Audio Auto-Mute Guardian - Armed (Earphones connected)",
                TrayState.STANDBY: "Audio Auto-Mute Guardian - Standby (Waiting for earphones)",
                TrayState.MUTED: "Audio Auto-Mute Guardian - Muted (Speakers muted)",
                TrayState.ERROR: "Audio Auto-Mute Guardian - Error",
            }
            self._icon.title = tooltips.get(state, "Audio Auto-Mute Guardian")

    def set_muted(self, muted: bool) -> None:
        """Update mute state."""
        self._muted = muted
        if muted:
            self.set_state(TrayState.MUTED)
        else:
            # Revert to armed/standby based on earphone connection
            pass
        self._rebuild_menu()

    def set_earphone_connected(self, connected: bool) -> None:
        """Update earphone connection state."""
        if connected and not self._muted:
            self.set_state(TrayState.ARMED)
        elif not connected and not self._muted:
            self.set_state(TrayState.STANDBY)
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


def create_tray_icon(**callbacks) -> TrayIcon:
    """Factory function to create tray icon."""
    return TrayIcon(**callbacks)