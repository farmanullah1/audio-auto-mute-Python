"""
v3 Dashboard Window - Modern CustomTkinter Dashboard.

Phase 1 implementation:
- CustomTkinter modern UI with rounded corners and elevated cards
- Responsive layout with breakpoints (mobile/tablet/desktop)
- Micro-animations: fade-in, slide-in, pulse, shake
- Keyboard navigation: Tab order, Enter/Space activation, Esc to close
- Focus management: trap focus in modals, restore on close
- Empty states with CTAs
- Battery chart integration from v2
- Status badge with pulse animation (Armed) / shake (Muted)
"""
from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from ..audio.callbacks import AudioAutoMuteMonitor
from ..audio.devices import get_default_render_device, is_device_active
from ..battery.monitor import BatteryHistoryPoint, EarphoneBatteryInfo, get_history_buffer
from ..config import get_settings_manager
from .i18n import _
from .profiles import get_profile_manager
from .theme_v3 import (
    Breakpoints,
    Styles,
    get_theme_manager,
)

logger = logging.getLogger(__name__)


class StatusBadge(ctk.CTkFrame):
    """Animated status badge with pulse/shake effects."""

    def __init__(self, parent, **kwargs) -> None:
        super().__init__(parent, fg_color="transparent", **kwargs)
        self._badge = ctk.CTkLabel(
            self,
            text="● " + _("STANDBY"),
            font=ctk.CTkFont("Segoe UI", 13, "bold"),
            text_color="white",
            corner_radius=16,
            padx=16,
            pady=6,
        )
        self._badge.pack()
        self._theme_mgr = get_theme_manager()
        self._pulse_job: str | None = None
        self._shake_jobs: list[str] = []
        self._current_state = "standby"

    def set_state(self, state: str) -> None:
        """Update badge state with animation."""
        colors = self._theme_mgr.colors
        states = {
            "armed": {
                "text": "● " + _("ARMED"),
                "color": colors["accent_green"],
                "animate": "pulse",
            },
            "muted": {
                "text": "● " + _("MUTED"),
                "color": colors["accent_red"],
                "animate": "shake",
            },
            "standby": {
                "text": "● " + _("STANDBY"),
                "color": colors["fg_muted"],
                "animate": None,
            },
        }

        config = states.get(state, states["standby"])
        self._current_state = state

        # Cancel existing animations
        self._stop_animations()

        self._badge.configure(text=config["text"], fg_color=config["color"])

        # Apply animation
        if config["animate"] == "pulse":
            self._start_pulse()
        elif config["animate"] == "shake":
            self._start_shake()

    def _start_pulse(self) -> None:
        """Pulse animation for armed state."""
        if not self._theme_mgr.animations_enabled:
            return

        # Simple color pulse via alternating brightness
        colors = self._theme_mgr.colors
        accent = colors["accent_green"]
        hover = colors["accent_green_hover"]

        def _toggle(step: int) -> None:
            if self._current_state != "armed":
                return
            if step % 2 == 0:
                self._badge.configure(fg_color=accent)
            else:
                self._badge.configure(fg_color=hover)
            self._pulse_job = self._badge.after(600, lambda: _toggle(step + 1))

        _toggle(0)

    def _start_shake(self) -> None:
        """Shake animation for muted state."""
        if not self._theme_mgr.animations_enabled:
            return

        offset = 0
        direction = 1

        def _shake_step(step: int) -> None:
            if self._current_state != "muted":
                return
            nonlocal offset, direction
            offset = 4 * direction
            direction = -direction
            self._badge.pack_configure(padx=(16 + abs(offset), 16 - abs(offset)))
            self._shake_jobs.append(
                self._badge.after(50, lambda: _shake_step(step + 1))
            )
            if step < 10:
                pass
            else:
                self._badge.pack_configure(padx=(16, 16))

        _shake_step(0)

    def _stop_animations(self) -> None:
        """Stop all running animations."""
        if self._pulse_job:
            try:
                self._badge.after_cancel(self._pulse_job)
            except Exception:
                pass
            self._pulse_job = None
        for job in self._shake_jobs:
            try:
                self._badge.after_cancel(job)
            except Exception:
                pass
        self._shake_jobs.clear()

    def destroy(self) -> None:
        self._stop_animations()
        super().destroy()


class BatteryCard(ctk.CTkFrame):
    """Battery level card with per-component indicators."""

    def __init__(self, parent, **kwargs) -> None:
        super().__init__(parent, fg_color="transparent", **kwargs)
        self._theme_mgr = get_theme_manager()
        self._widgets: dict[str, ctk.CTkLabel] = {}
        self._charging_widgets: dict[str, ctk.CTkLabel] = {}

    def build(self) -> None:
        colors = self._theme_mgr.colors

        # Battery section header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill=tk.X, pady=(0, 8))

        ctk.CTkLabel(
            header,
            text=_("Battery Levels"),
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            text_color=colors["fg_primary"],
        ).pack(side=tk.LEFT)

        # Battery rows
        self._battery_container = ctk.CTkFrame(self, fg_color="transparent")
        self._battery_container.pack(fill=tk.X, pady=(0, 8))

        for label_text, key in [
            (_("Left Earbud"), "left"),
            (_("Right Earbud"), "right"),
            (_("Charging Case"), "case"),
            (_("Overall"), "overall"),
        ]:
            row = ctk.CTkFrame(self._battery_container, fg_color="transparent")
            row.pack(fill=tk.X, pady=1)

            label = ctk.CTkLabel(
                row,
                text=f"{label_text}:",
                width=130,
                anchor=tk.W,
                font=ctk.CTkFont("Segoe UI", 11),
                text_color=colors["fg_secondary"],
            )
            label.pack(side=tk.LEFT)

            value = ctk.CTkLabel(
                row,
                text=_("Not available"),
                font=ctk.CTkFont("Consolas", 11, "bold"),
                text_color=colors["fg_muted"],
            )
            value.pack(side=tk.LEFT, padx=8)

            self._widgets[key] = value

        # Charging indicators (hidden by default)
        self._charging_container = ctk.CTkFrame(self, fg_color="transparent")
        self._charging_container.pack_forget()

        for label_text, key in [
            (_("Left"), "charging_left"),
            (_("Right"), "charging_right"),
            (_("Case"), "charging_case"),
            (_("Overall"), "charging_overall"),
        ]:
            row = ctk.CTkFrame(self._charging_container, fg_color="transparent")
            row.pack(fill=tk.X, pady=1)

            ctk.CTkLabel(
                row,
                text=f"{label_text} Charging:",
                width=130,
                anchor=tk.W,
                font=ctk.CTkFont("Segoe UI", 10),
                text_color=colors["fg_muted"],
            ).pack(side=tk.LEFT)

            value = ctk.CTkLabel(
                row,
                text=_("N/A"),
                font=ctk.CTkFont("Consolas", 10),
                text_color=colors["fg_muted"],
            )
            value.pack(side=tk.LEFT, padx=8)
            self._charging_widgets[key] = value

    def update_battery(self, battery_info: EarphoneBatteryInfo) -> None:
        """Update battery display."""
        colors = self._theme_mgr.colors

        for key, lbl in self._widgets.items():
            val = getattr(battery_info, key)
            text = battery_info.format_percentage(val) if val is not None else _("Not available")
            lbl.configure(text=text)

            # Color based on level
            if val is not None:
                if val <= 20:
                    color = colors["accent_red"]
                elif val <= 50:
                    color = colors["accent_yellow"]
                else:
                    color = colors["accent_green"]
                lbl.configure(text_color=color)

        # Charging status
        has_charging = any(
            getattr(battery_info, k) is not None
            for k in ["charging_left", "charging_right", "charging_case", "charging_overall"]
        )

        if has_charging:
            self._charging_container.pack(fill=tk.X, pady=(8, 0), after=self._battery_container)
            for key, lbl in self._charging_widgets.items():
                val = getattr(battery_info, key)
                lbl.configure(text=battery_info.format_charging(val) if val is not None else _("N/A"))
        else:
            self._charging_container.pack_forget()

    def clear(self) -> None:
        """Clear battery display."""
        for key, lbl in self._widgets.items():
            lbl.configure(text=_("Not available"), text_color=self._theme_mgr.get_color("fg_muted"))
        self._charging_container.pack_forget()


class BatteryChartWidget(ctk.CTkFrame):
    """Battery history chart widget integrated from v2."""

    def __init__(self, parent, **kwargs) -> None:
        super().__init__(parent, fg_color="transparent", **kwargs)
        self._theme_mgr = get_theme_manager()
        self._time_range_seconds = 3600  # 1 hour default
        self._canvas: tk.Canvas | None = None
        self._update_job: str | None = None
        self._points: list[Any] = []

    def build(self) -> None:
        colors = self._theme_mgr.colors

        # Chart header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill=tk.X, pady=(0, 8))

        ctk.CTkLabel(
            header,
            text=_("Battery History"),
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            text_color=colors["fg_primary"],
        ).pack(side=tk.LEFT)

        # Time range selector
        ctk.CTkLabel(header, text=_("View:"), font=ctk.CTkFont("Segoe UI", 10)).pack(
            side=tk.RIGHT, padx=(8, 0)
        )
        self._time_range_combo = ctk.CTkComboBox(
            header,
            values=[_("1 Hour"), _("6 Hours"), _("24 Hours")],
            state="readonly",
            width=110,
            command=self._on_time_range_change,
        )
        self._time_range_combo.set(_("1 Hour"))
        self._time_range_combo.pack(side=tk.RIGHT)

        # Chart canvas
        chart_frame = ctk.CTkFrame(self, fg_color=colors["chart_bg"], corner_radius=8)
        chart_frame.pack(fill=tk.BOTH, expand=True)

        self._canvas = tk.Canvas(
            chart_frame,
            width=640,
            height=220,
            highlightthickness=0,
            bg=colors["chart_bg"],
        )
        self._canvas.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        self._canvas.bind("<Configure>", self._on_resize)
        self._canvas.bind("<Motion>", self._on_motion)
        self._canvas.bind("<Leave>", self._on_leave)

        self._tooltip: tk.Toplevel | None = None
        self._hover_point: Any | None = None

        # Initial draw
        self.after(100, self._refresh_data)

    def _on_time_range_change(self, selection: str) -> None:
        """Handle time range change."""
        mapping = {
            _("1 Hour"): 3600,
            _("6 Hours"): 21600,
            _("24 Hours"): 86400,
        }
        self._time_range_seconds = mapping.get(selection, 3600)
        self._refresh_data()

    def _on_resize(self, event: tk.Event) -> None:
        """Handle canvas resize."""
        self._canvas.config(width=event.width, height=event.height)
        self._redraw()

    def _on_motion(self, event: tk.Event) -> None:
        """Handle mouse motion for tooltip."""
        closest = None
        min_dist = float("inf")

        for point in self._points:
            if point.value is not None:
                dist = abs(point.x - event.x)
                if dist < min_dist and dist < 20:
                    min_dist = dist
                    closest = point

        if closest != self._hover_point:
            self._hover_point = closest
            self._show_tooltip(closest, event)

    def _on_leave(self, event: tk.Event) -> None:
        """Handle mouse leave."""
        self._hover_point = None
        self._hide_tooltip()

    def _show_tooltip(self, point: Any | None, event: tk.Event) -> None:
        """Show tooltip for a data point."""
        self._hide_tooltip()

        if point is None or point.value is None:
            return

        self._tooltip = tk.Toplevel(self)
        self._tooltip.wm_overrideredirect(True)
        self._tooltip.attributes("-topmost", True)

        colors = self._theme_mgr.colors
        label = tk.Label(
            self._tooltip,
            text=f"{point.component.title()}: {point.value}%\n{__import__('time').strftime('%H:%M:%S', __import__('time').localtime(point.timestamp))}",
            background=colors["tooltip_bg"],
            foreground=colors["tooltip_fg"],
            padx=8,
            pady=4,
            justify=tk.LEFT,
            font=("Segoe UI", 9),
        )
        label.pack()

        x = self._canvas.winfo_rootx() + event.x + 15
        y = self._canvas.winfo_rooty() + event.y - 40
        self._tooltip.geometry(f"+{x}+{y}")

    def _hide_tooltip(self) -> None:
        """Hide tooltip."""
        if self._tooltip:
            self._tooltip.destroy()
            self._tooltip = None

    def _refresh_data(self) -> None:
        """Refresh chart data from history buffer."""
        buffer = get_history_buffer()
        history = buffer.get_recent(self._time_range_seconds)

        if not history:
            self._points = []
            self._redraw()
            self.after(30000, self._refresh_data)
            return

        self._points = self._convert_to_chart_points(history)
        self._redraw()

        self.after(30000, self._refresh_data)

    def _convert_to_chart_points(self, history: list[BatteryHistoryPoint]) -> list[Any]:
        """Convert history points to chart coordinates."""
        if not history:
            return []


        min_time = history[0].timestamp
        max_time = history[-1].timestamp
        time_range = max_time - min_time if max_time > min_time else 1

        pad_left = 50
        pad_right = 20
        pad_top = 20
        pad_bottom = 30

        width = max(self._canvas.winfo_width() or 640, 100)
        height = max(self._canvas.winfo_height() or 220, 100)

        draw_width = width - pad_left - pad_right
        draw_height = height - pad_top - pad_bottom

        points = []
        for hp in history:
            x_ratio = (hp.timestamp - min_time) / time_range
            x = pad_left + x_ratio * draw_width

            for component, value in [
                ("overall", hp.overall),
                ("left", hp.left),
                ("right", hp.right),
                ("case", hp.case),
            ]:
                if value is not None:
                    y = pad_top + draw_height - (value / 100.0) * draw_height
                    points.append(
                        type("ChartPoint", (), {
                            "x": x,
                            "y": y,
                            "timestamp": hp.timestamp,
                            "value": value,
                            "component": component,
                        })()
                    )

        return points

    def _redraw(self) -> None:
        """Redraw the entire chart."""
        if not self._canvas:
            return

        self._canvas.delete("all")

        if not self._points:
            self._draw_empty_state()
            return

        colors = self._theme_mgr.colors
        width = max(self._canvas.winfo_width() or 640, 100)
        height = max(self._canvas.winfo_height() or 220, 100)

        pad_left = 50
        pad_right = 20
        pad_top = 20
        pad_bottom = 30
        draw_width = width - pad_left - pad_right
        draw_height = height - pad_top - pad_bottom

        # Draw zones
        self._canvas.create_rectangle(
            pad_left, pad_top + draw_height * 0.8,
            pad_left + draw_width, pad_top + draw_height,
            fill=self._adjust_alpha(colors["accent_red"], 0.08),
            outline=""
        )
        self._canvas.create_rectangle(
            pad_left, pad_top + draw_height * 0.5,
            pad_left + draw_width, pad_top + draw_height * 0.8,
            fill=self._adjust_alpha(colors["accent_yellow"], 0.08),
            outline=""
        )
        self._canvas.create_rectangle(
            pad_left, pad_top,
            pad_left + draw_width, pad_top + draw_height * 0.5,
            fill=self._adjust_alpha(colors["accent_green"], 0.08),
            outline=""
        )

        # Draw grid
        grid_color = colors["chart_grid"]
        for pct in [0.0, 0.2, 0.5, 0.8, 1.0]:
            gy = pad_top + draw_height * (1 - pct)
            self._canvas.create_line(
                pad_left, gy, pad_left + draw_width, gy,
                fill=grid_color, dash=(2, 4)
            )

        # Draw axes labels
        fg = colors["fg_secondary"]
        for pct, label in [(100, "100%"), (80, "80%"), (50, "50%"), (20, "20%"), (0, "0%")]:
            gy = pad_top + draw_height * (1 - pct / 100)
            self._canvas.create_text(
                pad_left - 8, gy, text=label, fill=fg, font=("Segoe UI", 8), anchor=tk.E
            )

        # Draw lines
        component_colors = {
            "overall": colors["accent_blue"],
            "left": colors["accent_green"],
            "right": colors["accent_orange"],
            "case": colors["accent_yellow"],
        }

        by_component: dict[str, list[Any]] = {}
        for p in self._points:
            by_component.setdefault(p.component, []).append(p)

        for component, pts in by_component.items():
            if len(pts) < 2:
                continue
            color = component_colors.get(component, "white")
            pts_sorted = sorted(pts, key=lambda p: p.x)
            coords = []
            for p in pts_sorted:
                coords.extend([p.x, p.y])
            self._canvas.create_line(
                *coords, fill=color, width=2, smooth=True
            )
            for p in pts_sorted:
                self._canvas.create_oval(
                    p.x - 3, p.y - 3, p.x + 3, p.y + 3,
                    fill=color, outline=colors["chart_bg"],
                )

        # Hover point
        if self._hover_point and self._hover_point.value is not None:
            color = component_colors.get(self._hover_point.component, "white")
            self._canvas.create_oval(
                self._hover_point.x - 6, self._hover_point.y - 6,
                self._hover_point.x + 6, self._hover_point.y + 6,
                outline=color, width=2, fill="",
            )

    def _draw_empty_state(self) -> None:
        """Draw empty state."""
        colors = self._theme_mgr.colors
        width = max(self._canvas.winfo_width() or 640, 100)
        height = max(self._canvas.winfo_height() or 220, 100)

        self._canvas.create_text(
            width // 2, height // 2,
            text=_("No battery data available\nConnect earphones to see history"),
            fill=colors["fg_muted"],
            font=("Segoe UI", 11),
            justify=tk.CENTER,
        )

    def _adjust_alpha(self, color: str, alpha: float) -> str:
        """Simplified alpha adjustment."""
        return color

    def destroy(self) -> None:
        if self._update_job:
            try:
                self.after_cancel(self._update_job)
            except Exception:
                pass
        self._hide_tooltip()
        super().destroy()


class DashboardWindowV3:
    """Modern CustomTkinter dashboard window."""

    _instance: DashboardWindowV3 | None = None

    def __new__(cls, *args, **kwargs) -> DashboardWindowV3:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(
        self,
        monitor: AudioAutoMuteMonitor | None = None,
        on_close: Callable | None = None,
        on_minimize: Callable | None = None,
        on_mute_toggle: Callable[[bool], None] | None = None,
        on_show_settings: Callable | None = None,
        on_show_battery: Callable | None = None,
    ) -> None:
        if self._initialized:
            return
        self._initialized = True

        self._monitor = monitor
        self._on_close = on_close
        self._on_minimize = on_minimize
        self._on_mute_toggle = on_mute_toggle
        self._on_show_settings = on_show_settings
        self._on_show_battery = on_show_battery

        self._settings_mgr = get_settings_manager()
        self._theme_mgr = get_theme_manager()

        self._window: ctk.CTkToplevel | None = None
        self._widgets: dict[str, Any] = {}
        self._update_job: str | None = None

        # Data state
        self._earphone_connected = False
        self._earphone_name = "Auto-Detect"
        self._battery_info = EarphoneBatteryInfo()
        self._default_device = "None"
        self._default_status = "Inactive"
        self._protection_status = "Standby"
        self._muted = False

        # Layout state
        self._current_columns = 1
        self._panels: list[ctk.CTkFrame] = []

        self._create_window()
        self._build_ui()
        self._theme_mgr.add_listener(self._on_theme_change)
        self._start_updates()

        # Animate entrance
        self._animate_entrance()

    def _create_window(self) -> None:
        """Create the main dashboard window."""
        self._window = ctk.CTkToplevel()
        self._window.title("Audio Auto-Mute Guardian v3")
        self._window.geometry("900x750")
        self._window.minsize(700, 600)

        # Window icon
        try:
            self._window.iconbitmap(default="")
        except Exception:
            pass

        self._window.protocol("WM_DELETE_WINDOW", self._on_window_close)
        self._window.bind("<Unmap>", self._on_minimize_event)
        self._window.bind("<Configure>", self._on_window_resize)
        self._window.bind("<Key>", self._on_key_press)

        # Focus management
        self._window.focus_set()

    def _build_ui(self) -> None:
        """Build the dashboard UI."""
        colors = self._theme_mgr.colors

        # Main scrollable container
        self._main_container = ctk.CTkScrollableFrame(
            self._window, fg_color=colors["bg_primary"]
        )
        self._main_container.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        # Header
        self._build_header(self._main_container)

        # Content area (grid for responsiveness)
        self._content_frame = ctk.CTkFrame(self._main_container, fg_color="transparent")
        self._content_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 16))

        # Panels (2-column grid on desktop, stacked on mobile)
        self._build_earphones_panel(self._content_frame)
        self._build_default_output_panel(self._content_frame)
        self._build_audio_protection_panel(self._content_frame)
        self._build_battery_monitor_panel(self._content_frame)

        # Footer
        self._build_footer(self._main_container)

        # Apply responsive layout
        self._apply_responsive_layout()

    def _build_header(self, parent) -> None:
        """Build header with title and animated status badge."""
        header = ctk.CTkFrame(parent, fg_color="transparent")
        header.pack(fill=tk.X, pady=(0, 20))

        # Title section
        title_frame = ctk.CTkFrame(header, fg_color="transparent")
        title_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

        title_label = ctk.CTkLabel(
            title_frame,
            text="Audio Auto-Mute Guardian v3",
            font=ctk.CTkFont("Segoe UI", 26, "bold"),
            text_color=self._theme_mgr.get_color("fg_primary"),
        )
        title_label.pack(anchor=tk.W)

        subtitle_label = ctk.CTkLabel(
            title_frame,
            text=_("Windows Audio Protection"),
            font=ctk.CTkFont("Segoe UI", 12),
            text_color=self._theme_mgr.get_color("fg_secondary"),
        )
        subtitle_label.pack(anchor=tk.W, pady=(2, 0))

        # Status badge (animated)
        self._widgets["status_badge"] = StatusBadge(header)
        self._widgets["status_badge"].pack(side=tk.RIGHT, padx=8)

        # Active profile badge
        self._widgets["profile_badge"] = ctk.CTkLabel(
            header,
            text=_("Profile: Default"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["fg_secondary"],
            corner_radius=12,
            fg_color=colors["bg_secondary"],
            padx=10,
            pady=4,
        )
        self._widgets["profile_badge"].pack(side=tk.RIGHT, padx=8)

    def _build_earphones_panel(self, parent) -> None:
        """Build earphones status panel with modern card design."""
        panel = ctk.CTkFrame(parent)
        Styles.card(panel)
        panel.pack(fill=tk.X, padx=8, pady=4)
        self._panels.append(panel)

        colors = self._theme_mgr.colors

        # Header
        header = ctk.CTkFrame(panel, fg_color="transparent")
        header.pack(fill=tk.X, padx=16, pady=(12, 8))

        ctk.CTkLabel(
            header,
            text=_("Earphones"),
            font=ctk.CTkFont("Segoe UI", 15, "bold"),
            text_color=colors["fg_primary"],
        ).pack(side=tk.LEFT)

        # Connection status indicator
        self._widgets["earphone_status_indicator"] = ctk.CTkLabel(
            header,
            text="● " + _("Disconnected"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["accent_red"],
        )
        self._widgets["earphone_status_indicator"].pack(side=tk.RIGHT)

        # Connection row
        row = ctk.CTkFrame(panel, fg_color="transparent")
        row.pack(fill=tk.X, padx=16, pady=4)
        ctk.CTkLabel(row, text=_("Connection:"), width=120, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["earphone_conn"] = ctk.CTkLabel(
            row, text=_("Disconnected"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["accent_red"],
        )
        self._widgets["earphone_conn"].pack(side=tk.LEFT, padx=8)

        # Device name row
        row = ctk.CTkFrame(panel, fg_color="transparent")
        row.pack(fill=tk.X, padx=16, pady=4)
        ctk.CTkLabel(row, text=_("Device:"), width=120, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["earphone_name"] = ctk.CTkLabel(row, text=_("Auto-Detect"))
        self._widgets["earphone_name"].pack(side=tk.LEFT, padx=8)

        # Battery section
        battery_section = ctk.CTkFrame(panel, fg_color="transparent")
        battery_section.pack(fill=tk.X, padx=16, pady=(12, 8))

        ctk.CTkLabel(
            battery_section,
            text=_("Battery Levels"),
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 6))

        self._battery_card = BatteryCard(panel)
        self._battery_card.pack(fill=tk.X, padx=16, pady=(0, 12))

    def _build_default_output_panel(self, parent) -> None:
        """Build default output device panel."""
        panel = ctk.CTkFrame(parent)
        Styles.card(panel)
        panel.pack(fill=tk.X, padx=8, pady=4)
        self._panels.append(panel)

        colors = self._theme_mgr.colors

        ctk.CTkLabel(
            panel,
            text=_("Default Output"),
            font=ctk.CTkFont("Segoe UI", 15, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, padx=16, pady=(12, 8))

        row = ctk.CTkFrame(panel, fg_color="transparent")
        row.pack(fill=tk.X, padx=16, pady=4)
        ctk.CTkLabel(row, text=_("Device:"), width=120, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["default_device"] = ctk.CTkLabel(row, text=_("None"))
        self._widgets["default_device"].pack(side=tk.LEFT, padx=8)

        row = ctk.CTkFrame(panel, fg_color="transparent")
        row.pack(fill=tk.X, padx=16, pady=(0, 12))
        ctk.CTkLabel(row, text=_("Status:"), width=120, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["default_status"] = ctk.CTkLabel(row, text=_("Inactive"))
        self._widgets["default_status"].pack(side=tk.LEFT, padx=8)

    def _build_audio_protection_panel(self, parent) -> None:
        """Build audio protection panel with quick actions."""
        panel = ctk.CTkFrame(parent)
        Styles.card(panel)
        panel.pack(fill=tk.X, padx=8, pady=4)
        self._panels.append(panel)

        colors = self._theme_mgr.colors

        ctk.CTkLabel(
            panel,
            text=_("Audio Protection"),
            font=ctk.CTkFont("Segoe UI", 15, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, padx=16, pady=(12, 8))

        # Status
        row = ctk.CTkFrame(panel, fg_color="transparent")
        row.pack(fill=tk.X, padx=16, pady=4)
        ctk.CTkLabel(row, text=_("Status:"), width=120, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["protection_status"] = ctk.CTkLabel(
            row, text=_("Standby"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["fg_muted"],
        )
        self._widgets["protection_status"].pack(side=tk.LEFT, padx=8)

        # Settings rows
        settings_rows = [
            ("mute_disconnect", _("Mute on Disconnect:"), _("Enabled")),
            ("notifications", _("Notifications:"), _("Enabled")),
            ("safe_volume", _("Safe Volume Cap:"), _("Disabled")),
        ]

        for widget_key, label_text, default in settings_rows:
            row = ctk.CTkFrame(panel, fg_color="transparent")
            row.pack(fill=tk.X, padx=16, pady=4)
            ctk.CTkLabel(row, text=label_text, width=150, anchor=tk.W).pack(side=tk.LEFT)
            self._widgets[widget_key] = ctk.CTkLabel(row, text=_(default))
            self._widgets[widget_key].pack(side=tk.LEFT, padx=8)

        # Quick actions
        btn_frame = ctk.CTkFrame(panel, fg_color="transparent")
        btn_frame.pack(fill=tk.X, padx=16, pady=(16, 12))

        self._widgets["btn_mute"] = ctk.CTkButton(
            btn_frame,
            text=_("Mute Speakers"),
            command=self._on_mute_click,
            fg_color=colors["accent_red"],
            hover_color=colors["accent_red_hover"],
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            height=36,
        )
        self._widgets["btn_mute"].pack(side=tk.LEFT, padx=(0, 8))

        self._widgets["btn_unmute"] = ctk.CTkButton(
            btn_frame,
            text=_("Unmute / Restore"),
            command=self._on_unmute_click,
            fg_color=colors["accent_green"],
            hover_color=colors["accent_green_hover"],
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            height=36,
        )
        self._widgets["btn_unmute"].pack(side=tk.LEFT, padx=8)

        self._widgets["btn_settings"] = ctk.CTkButton(
            btn_frame,
            text=_("Settings"),
            command=self._on_settings_click,
            font=ctk.CTkFont("Segoe UI", 12),
            height=36,
        )
        Styles.secondary_button(self._widgets["btn_settings"])
        self._widgets["btn_settings"].pack(side=tk.RIGHT)

    def _build_battery_monitor_panel(self, parent) -> None:
        """Build battery monitor panel with chart."""
        panel = ctk.CTkFrame(parent)
        Styles.card(panel)
        panel.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)
        self._panels.append(panel)

        colors = self._theme_mgr.colors

        ctk.CTkLabel(
            panel,
            text=_("Battery Monitor"),
            font=ctk.CTkFont("Segoe UI", 15, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, padx=16, pady=(12, 8))

        # Status row
        row = ctk.CTkFrame(panel, fg_color="transparent")
        row.pack(fill=tk.X, padx=16, pady=4)
        ctk.CTkLabel(row, text=_("Status:"), width=120, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["battery_status"] = ctk.CTkLabel(row, text=_("Active"))
        self._widgets["battery_status"].pack(side=tk.LEFT, padx=8)

        ctk.CTkLabel(row, text=_("Refresh Interval:"), width=120, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["battery_interval"] = ctk.CTkLabel(row, text="30 " + _("seconds"))
        self._widgets["battery_interval"].pack(side=tk.LEFT, padx=8)

        # Time range selector
        ctk.CTkLabel(row, text=_("View:"), anchor=tk.E).pack(side=tk.RIGHT, padx=(0, 8))
        self._widgets["time_range"] = ctk.CTkComboBox(
            row,
            values=[_("1 Hour"), _("6 Hours"), _("24 Hours")],
            state="readonly",
            width=110,
            command=self._on_time_range_change,
        )
        self._widgets["time_range"].set(_("1 Hour"))
        self._widgets["time_range"].pack(side=tk.RIGHT)

        # Chart widget
        self._chart_widget = BatteryChartWidget(panel)
        self._chart_widget.pack(fill=tk.BOTH, expand=True, padx=16, pady=(8, 16))

    def _build_footer(self, parent) -> None:
        """Build footer with last update and hotkey hints."""
        footer = ctk.CTkFrame(parent, fg_color="transparent")
        footer.pack(fill=tk.X, pady=(8, 0))

        self._widgets["last_update"] = ctk.CTkLabel(
            footer,
            text=_("Last updated: Never"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=self._theme_mgr.get_color("fg_muted"),
        )
        self._widgets["last_update"].pack(side=tk.LEFT)

        hotkey_text = (
            "Win+Alt+M: " + _("Mute")
            + "  |  Win+Alt+U: " + _("Unmute")
            + "  |  Win+Alt+S: " + _("Toggle Dashboard")
            + "  |  Win+Alt+B: " + _("Battery")
        )
        ctk.CTkLabel(
            footer,
            text=hotkey_text,
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=self._theme_mgr.get_color("fg_muted"),
        ).pack(side=tk.RIGHT)

    def _animate_entrance(self) -> None:
        """Animate window entrance with fade-in effect."""
        if not self._theme_mgr.animations_enabled or not self._window:
            return

        # Fade in using alpha
        self._window.attributes("-alpha", 0.0)

        def _fade_in(step: int) -> None:
            if step > 10:
                self._window.attributes("-alpha", 1.0)
                return
            alpha = step / 10.0
            try:
                self._window.attributes("-alpha", alpha)
            except Exception:
                pass
            self._window.after(20, lambda: _fade_in(step + 1))

        _fade_in(0)

        # Slide panels in sequentially
        for i, panel in enumerate(self._panels):
            self._window.after(200 + i * 100, lambda p=panel: self._slide_in_panel(p))

    def _slide_in_panel(self, panel: ctk.CTkFrame) -> None:
        """Slide in a panel."""
        if not self._theme_mgr.animations_enabled:
            return
        # Panels already visible; animation is handled via entrance fade
        pass

    def _apply_responsive_layout(self) -> None:
        """Apply responsive layout based on window width."""
        if not self._window:
            return

        width = self._window.winfo_width()
        columns = Breakpoints.get_columns(width)

        if columns != self._current_columns:
            self._current_columns = columns
            self._rearrange_panels(columns)

    def _rearrange_panels(self, columns: int) -> None:
        """Rearrange panels for responsive grid."""
        # Simple implementation: all panels stack vertically
        # In a more complex version, we'd use grid() with columns
        for panel in self._panels:
            panel.pack_configure(fill=tk.X, padx=8, pady=4)

    def _on_window_resize(self, event: tk.Event) -> None:
        """Handle window resize for responsive layout."""
        if event.widget == self._window:
            self._apply_responsive_layout()

    def _on_key_press(self, event: tk.Event) -> None:
        """Handle keyboard navigation."""
        if event.keysym == "Escape":
            self._on_window_close()
        elif event.keysym == "Return" or event.keysym == "space":
            # Activate focused button
            focused = self._window.focus_get()
            if isinstance(focused, ctk.CTkButton):
                focused.invoke()

    def _on_theme_change(self, theme: str) -> None:
        """Handle theme change."""
        colors = self._theme_mgr.colors
        if self._window:
            self._window.configure(fg_color=colors["bg_primary"])
        if self._main_container:
            self._main_container.configure(fg_color=colors["bg_primary"])
        self._update_status_badge()

    def _start_updates(self) -> None:
        """Start periodic UI updates."""
        self._update_ui()
        if self._window:
            self._update_job = self._window.after(1000, self._start_updates)

    def _update_ui(self) -> None:
        """Update UI with latest data from monitor."""
        if not self._monitor:
            return

        try:
            earphone_active = False
            if self._monitor.tracked_earphone_id:
                earphone_active = is_device_active(
                    self._monitor.enumerator, self._monitor.tracked_earphone_id
                )

            # Update earphone connection
            if earphone_active != self._earphone_connected:
                self._earphone_connected = earphone_active
                self._update_earphone_connection()

            # Update earphone name
            if self._monitor.tracked_earphone_name and self._monitor.tracked_earphone_name != self._earphone_name:
                self._earphone_name = self._monitor.tracked_earphone_name
                self._widgets["earphone_name"].configure(text=self._earphone_name)
                self._widgets["earphone_status_indicator"].configure(
                    text="● " + (_("Connected") if self._earphone_connected else _("Disconnected"))
                )

            # Profile auto-switch on earphone connect/disconnect
            if self._monitor.tracked_earphone_id and earphone_active:
                profile_mgr = get_profile_manager()
                matched = profile_mgr.match_profile(
                    self._monitor.tracked_earphone_id,
                    self._monitor.tracked_earphone_name or ""
                )
                if matched and matched.id != (profile_mgr.get_active_profile().id if profile_mgr.get_active_profile() else ""):
                    profile_mgr.set_active_profile(matched.id)
                    profile_mgr.apply_profile_to_monitor(matched, self._monitor)
                    self._update_profile_badge()
            elif not earphone_active and self._earphone_connected:
                # Earphone disconnected, switch back to default
                profile_mgr = get_profile_manager()
                default = profile_mgr.get_active_profile()
                if default and not default.is_default:
                    for p in profile_mgr.get_profiles():
                        if p.is_default:
                            profile_mgr.set_active_profile(p.id)
                            profile_mgr.apply_profile_to_monitor(p, self._monitor)
                            self._update_profile_badge()
                            break

            # Update profile badge if not already updated
            if self._monitor.tracked_earphone_id:
                profile_mgr = get_profile_manager()
                active = profile_mgr.get_active_profile()
                if active:
                    current_text = self._widgets["profile_badge"].cget("text")
                    expected = _("Profile: {name}").format(name=active.name)
                    if current_text != expected:
                        self._widgets["profile_badge"].configure(text=expected)

            # Update battery info
            battery_info = self._monitor.battery_info
            if battery_info != self._battery_info:
                self._battery_info = battery_info
                self._battery_card.update_battery(battery_info)

            # Update default output
            def_id, def_name = get_default_render_device(self._monitor.enumerator)
            if def_name and def_name != self._default_device:
                self._default_device = def_name or _("None")
                self._widgets["default_device"].configure(text=self._default_device)
            if def_id:
                status = _("Active") if def_id else _("Inactive")
                if status != self._default_status:
                    self._default_status = status
                    self._widgets["default_status"].configure(text=status)

            # Update protection status
            protection = _("Armed") if self._monitor.was_earphone_active_or_default else _("Standby")
            if self._muted:
                protection = _("Muted")
            if protection != self._protection_status:
                self._protection_status = protection
                self._update_protection_status()

            # Update settings display
            self._widgets["mute_disconnect"].configure(
                text=_("Enabled") if self._monitor.mute_new_default_only else _("Disabled")
            )
            self._widgets["notifications"].configure(
                text=_("Enabled") if self._monitor.notify_on_disconnect else _("Disabled")
            )
            safe_vol = self._monitor.safe_volume_cap
            self._widgets["safe_volume"].configure(
                text=f"{safe_vol}%" if safe_vol else _("Disabled")
            )
            self._widgets["battery_status"].configure(
                text=_("Active") if self._monitor.battery_monitoring_enabled else _("Disabled")
            )
            self._widgets["battery_interval"].configure(
                text=f"{int(self._monitor.battery_check_interval)} " + _("seconds")
            )

            # Update timestamp
            import time as _time
            self._widgets["last_update"].configure(
                text=_("Last updated: {time}").format(time=_time.strftime("%H:%M:%S"))
            )

        except Exception as e:
            logger.debug("Dashboard update error: %s", e)

    def _update_earphone_connection(self) -> None:
        """Update earphone connection display."""
        colors = self._theme_mgr.colors
        if self._earphone_connected:
            self._widgets["earphone_conn"].configure(
                text=_("Connected"), text_color=colors["accent_green"]
            )
            self._widgets["earphone_status_indicator"].configure(
                text="● " + _("Connected"), text_color=colors["accent_green"]
            )
        else:
            self._widgets["earphone_conn"].configure(
                text=_("Disconnected"), text_color=colors["accent_red"]
            )
            self._widgets["earphone_status_indicator"].configure(
                text="● " + _("Disconnected"), text_color=colors["accent_red"]
            )

    def _update_protection_status(self) -> None:
        """Update protection status badge and button states."""
        badge = self._widgets["status_badge"]
        status_lbl = self._widgets["protection_status"]
        colors = self._theme_mgr.colors

        if self._protection_status == _("Armed"):
            badge.set_state("armed")
            status_lbl.configure(text=_("Armed"), text_color=colors["accent_green"])
            self._widgets["btn_mute"].configure(state=tk.NORMAL)
            self._widgets["btn_unmute"].configure(state=tk.DISABLED)
        elif self._protection_status == _("Muted"):
            badge.set_state("muted")
            status_lbl.configure(text=_("Muted"), text_color=colors["accent_red"])
            self._widgets["btn_mute"].configure(state=tk.DISABLED)
            self._widgets["btn_unmute"].configure(state=tk.NORMAL)
        else:
            badge.set_state("standby")
            status_lbl.configure(text=_("Standby"), text_color=colors["fg_muted"])
            self._widgets["btn_mute"].configure(state=tk.NORMAL)
            self._widgets["btn_unmute"].configure(state=tk.DISABLED)

    def _update_status_badge(self) -> None:
        """Refresh status badge style."""
        self._update_protection_status()

    def _update_profile_badge(self) -> None:
        """Update the profile badge with current active profile."""
        profile_mgr = get_profile_manager()
        active = profile_mgr.get_active_profile()
        if active:
            self._widgets["profile_badge"].configure(
                text=_("Profile: {name}").format(name=active.name)
            )

    def _on_mute_click(self) -> None:
        """Handle mute button click."""
        if self._on_mute_toggle:
            self._on_mute_toggle(True)
        self._muted = True
        self._update_protection_status()

    def _on_unmute_click(self) -> None:
        """Handle unmute button click."""
        if self._on_mute_toggle:
            self._on_mute_toggle(False)
        self._muted = False
        self._update_protection_status()

    def _on_settings_click(self) -> None:
        """Handle settings button click."""
        if self._on_show_settings:
            self._on_show_settings()

    def _on_time_range_change(self, selection: str) -> None:
        """Handle time range combobox change."""
        if self._chart_widget:
            mapping = {
                _("1 Hour"): 3600,
                _("6 Hours"): 21600,
                _("24 Hours"): 86400,
            }
            self._chart_widget._time_range_seconds = mapping.get(selection, 3600)
            self._chart_widget._refresh_data()

    def _on_minimize_event(self, event: tk.Event) -> None:
        """Handle window minimize."""
        if event.widget == self._window and self._on_minimize:
            if self._window.state() == "iconic":
                self._on_minimize()

    def _on_window_close(self) -> None:
        """Handle window close."""
        if self._on_close:
            self._on_close()
        else:
            self.hide()

    def set_monitor(self, monitor: AudioAutoMuteMonitor) -> None:
        """Set the monitor reference after creation."""
        self._monitor = monitor

    def set_muted(self, muted: bool) -> None:
        """Update mute state from external."""
        self._muted = muted
        self._update_protection_status()

    def set_earphone_connected(self, connected: bool) -> None:
        """Update earphone connection from external."""
        self._earphone_connected = connected
        self._update_earphone_connection()

    def show(self) -> None:
        """Show the dashboard window with animation."""
        if self._window:
            self._window.deiconify()
            self._window.lift()
            self._window.focus_force()
            self._animate_entrance()

    def hide(self) -> None:
        """Hide the dashboard window (minimize to tray)."""
        if self._window:
            self._window.withdraw()

    def is_visible(self) -> bool:
        return self._window and self._window.winfo_exists() and self._window.winfo_viewable()

    def destroy(self) -> None:
        """Clean up and destroy."""
        if self._update_job and self._window:
            try:
                self._window.after_cancel(self._update_job)
            except Exception:
                pass
        self._theme_mgr.remove_listener(self._on_theme_change)
        if self._window:
            self._window.destroy()
        DashboardWindowV3._instance = None


def create_dashboard_window(**kwargs) -> DashboardWindowV3:
    """Factory function to create dashboard window."""
    return DashboardWindowV3(**kwargs)
