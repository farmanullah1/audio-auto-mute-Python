"""
Battery history chart for Audio Auto-Mute Guardian.
Custom Canvas-based chart with no external dependencies.
"""
import time
import tkinter as tk
from tkinter import ttk
from typing import List, Optional, Tuple
from dataclasses import dataclass

from ..battery.monitor import BatteryHistoryPoint, get_history_buffer
from .theme import get_theme_manager


@dataclass
class ChartPoint:
    """A point on the chart with screen coordinates."""
    x: float
    y: float
    timestamp: float
    value: Optional[int]
    component: str  # 'overall', 'left', 'right', 'case'


class BatteryChart(ttk.Frame):
    """
    Battery history chart widget.
    Displays line chart of battery percentage over time.
    Features:
    - Colored zones (green >50%, yellow 20-50%, red <20%)
    - Multiple series (overall, left, right, case)
    - Tooltip on hover
    - Auto-refresh
    - Responsive resizing
    """

    def __init__(
        self,
        parent,
        width: int = 600,
        height: int = 200,
        max_history_seconds: int = 3600,  # 1 hour default view
        **kwargs
    ) -> None:
        super().__init__(parent, **kwargs)

        self._width = width
        self._height = height
        self._max_history_seconds = max_history_seconds
        self._theme_manager = get_theme_manager()

        self._points: List[ChartPoint] = []
        self._hover_point: Optional[ChartPoint] = None
        self._tooltip: Optional[tk.Toplevel] = None

        self._setup_ui()
        self._bind_events()
        self._theme_manager.add_listener(self._on_theme_change)

        # Initial draw
        self.after(100, self._refresh_data)

    def _setup_ui(self) -> None:
        """Setup the chart canvas and UI elements."""
        self._canvas = tk.Canvas(
            self,
            width=self._width,
            height=self._height,
            highlightthickness=0,
            bg=self._theme_manager.get_color("chart_bg"),
        )
        self._canvas.pack(fill=tk.BOTH, expand=True)

        # Legend frame
        self._legend_frame = ttk.Frame(self)
        self._legend_frame.pack(fill=tk.X, pady=(4, 0))

        self._legend_labels = {}
        for component, color in [
            ("Overall", self._theme_manager.get_color("accent_blue")),
            ("Left", self._theme_manager.get_color("accent_green")),
            ("Right", self._theme_manager.get_color("accent_orange")),
            ("Case", self._theme_manager.get_color("accent_yellow")),
        ]:
            frame = ttk.Frame(self._legend_frame)
            frame.pack(side=tk.LEFT, padx=8)
            canvas = tk.Canvas(frame, width=16, height=16, highlightthickness=0,
                             bg=self._theme_manager.get_color("bg_primary"))
            canvas.create_line(2, 8, 14, 8, fill=color, width=2)
            canvas.pack(side=tk.LEFT)
            label = ttk.Label(frame, text=component)
            label.pack(side=tk.LEFT, padx=(4, 0))
            self._legend_labels[component] = (canvas, label, color)

    def _bind_events(self) -> None:
        """Bind mouse events for tooltip."""
        self._canvas.bind("<Motion>", self._on_motion)
        self._canvas.bind("<Leave>", self._on_leave)
        self._canvas.bind("<Configure>", self._on_resize)

    def _on_theme_change(self, theme: str) -> None:
        """Handle theme change."""
        self._canvas.configure(bg=self._theme_manager.get_color("chart_bg"))
        self._redraw()

    def _on_resize(self, event: tk.Event) -> None:
        """Handle canvas resize."""
        self._width = event.width
        self._height = event.height
        self._canvas.config(width=self._width, height=self._height)
        self._redraw()

    def _on_motion(self, event: tk.Event) -> None:
        """Handle mouse motion for tooltip."""
        closest = None
        min_dist = float('inf')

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

    def _show_tooltip(self, point: Optional[ChartPoint], event: tk.Event) -> None:
        """Show tooltip for a data point."""
        self._hide_tooltip()

        if point is None or point.value is None:
            return

        self._tooltip = tk.Toplevel(self)
        self._tooltip.wm_overrideredirect(True)
        self._tooltip.attributes("-topmost", True)

        bg = self._theme_manager.get_color("tooltip_bg")
        fg = self._theme_manager.get_color("tooltip_fg")

        label = tk.Label(
            self._tooltip,
            text=f"{point.component}: {point.value}%\n{time.strftime('%H:%M:%S', time.localtime(point.timestamp))}",
            background=bg,
            foreground=fg,
            padx=8,
            pady=4,
            justify=tk.LEFT,
            font=("Segoe UI", 9),
        )
        label.pack()

        # Position tooltip near cursor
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
        history = buffer.get_recent(self._max_history_seconds)

        if not history:
            self._points = []
            self._redraw()
            return

        # Convert to chart points
        self._points = self._convert_to_chart_points(history)
        self._redraw()

        # Schedule next refresh (30 seconds)
        self.after(30000, self._refresh_data)

    def _convert_to_chart_points(self, history: List[BatteryHistoryPoint]) -> List[ChartPoint]:
        """Convert history points to chart coordinates."""
        if not history:
            return []

        # Find time range
        min_time = history[0].timestamp
        max_time = history[-1].timestamp
        time_range = max_time - min_time if max_time > min_time else 1

        # Padding
        pad_left = 50
        pad_right = 20
        pad_top = 20
        pad_bottom = 30

        draw_width = self._width - pad_left - pad_right
        draw_height = self._height - pad_top - pad_bottom

        points = []

        for hp in history:
            # X position based on time
            x_ratio = (hp.timestamp - min_time) / time_range
            x = pad_left + x_ratio * draw_width

            # Y position for each component
            for component, value in [
                ("overall", hp.overall),
                ("left", hp.left),
                ("right", hp.right),
                ("case", hp.case),
            ]:
                if value is not None:
                    y = pad_top + draw_height - (value / 100.0) * draw_height
                    points.append(ChartPoint(
                        x=x,
                        y=y,
                        timestamp=hp.timestamp,
                        value=value,
                        component=component,
                    ))

        return points

    def _redraw(self) -> None:
        """Redraw the entire chart."""
        self._canvas.delete("all")

        if not self._points:
            self._draw_empty_state()
            return

        colors = self._theme_manager.colors
        pad_left = 50
        pad_right = 20
        pad_top = 20
        pad_bottom = 30
        draw_width = self._width - pad_left - pad_right
        draw_height = self._height - pad_top - pad_bottom

        # Draw background zones
        self._draw_zones(pad_left, pad_top, draw_width, draw_height)

        # Draw grid
        self._draw_grid(pad_left, pad_top, draw_width, draw_height)

        # Draw axes
        self._draw_axes(pad_left, pad_top, draw_width, draw_height)

        # Draw lines for each component
        self._draw_lines()

        # Draw hover point highlight
        if self._hover_point:
            self._draw_hover_point()

    def _draw_empty_state(self) -> None:
        """Draw empty state message."""
        self._canvas.create_text(
            self._width // 2,
            self._height // 2,
            text="No battery data available\nConnect earphones to see history",
            fill=self._theme_manager.get_color("fg_muted"),
            font=("Segoe UI", 11),
            justify=tk.CENTER,
        )

    def _draw_zones(self, x: int, y: int, w: int, h: int) -> None:
        """Draw colored background zones."""
        colors = self._theme_manager.colors
        # Red zone (0-20%)
        self._canvas.create_rectangle(
            x, y + h * 0.8, x + w, y + h,
            fill=self._adjust_alpha(colors["accent_red"], 0.08),
            outline=""
        )
        # Yellow zone (20-50%)
        self._canvas.create_rectangle(
            x, y + h * 0.5, x + w, y + h * 0.8,
            fill=self._adjust_alpha(colors["accent_yellow"], 0.08),
            outline=""
        )
        # Green zone (50-100%)
        self._canvas.create_rectangle(
            x, y, x + w, y + h * 0.5,
            fill=self._adjust_alpha(colors["accent_green"], 0.08),
            outline=""
        )

    def _draw_grid(self, x: int, y: int, w: int, h: int) -> None:
        """Draw grid lines."""
        grid_color = self._theme_manager.get_color("chart_grid")

        # Horizontal grid lines (0%, 20%, 50%, 80%, 100%)
        for pct in [0.0, 0.2, 0.5, 0.8, 1.0]:
            gy = y + h * (1 - pct)
            self._canvas.create_line(x, gy, x + w, gy, fill=grid_color, dash=(2, 4))

        # Vertical grid lines (time)
        for i in range(6):
            gx = x + (w * i / 5)
            self._canvas.create_line(gx, y, gx, y + h, fill=grid_color, dash=(2, 4))

    def _draw_axes(self, x: int, y: int, w: int, h: int) -> None:
        """Draw axis labels."""
        fg = self._theme_manager.get_color("fg_secondary")

        # Y-axis labels
        for pct, label in [(100, "100%"), (80, "80%"), (50, "50%"), (20, "20%"), (0, "0%")]:
            gy = y + h * (1 - pct / 100)
            self._canvas.create_text(
                x - 8, gy, text=label, fill=fg, font=("Segoe UI", 8), anchor=tk.E
            )

        # X-axis time labels
        if self._points:
            min_time = min(p.timestamp for p in self._points)
            max_time = max(p.timestamp for p in self._points)
            for i in range(6):
                gx = x + (w * i / 5)
                t = min_time + (max_time - min_time) * (i / 5)
                self._canvas.create_text(
                    gx, y + h + 18, text=time.strftime("%H:%M", time.localtime(t)),
                    fill=fg, font=("Segoe UI", 8), anchor=tk.N
                )

    def _draw_lines(self) -> None:
        """Draw line series for each component."""
        component_colors = {
            "overall": self._theme_manager.get_color("accent_blue"),
            "left": self._theme_manager.get_color("accent_green"),
            "right": self._theme_manager.get_color("accent_orange"),
            "case": self._theme_manager.get_color("accent_yellow"),
        }

        # Group points by component
        by_component = {}
        for p in self._points:
            by_component.setdefault(p.component, []).append(p)

        for component, points in by_component.items():
            if len(points) < 2:
                continue

            color = component_colors.get(component, "white")
            points_sorted = sorted(points, key=lambda p: p.x)

            # Draw line
            coords = []
            for p in points_sorted:
                coords.extend([p.x, p.y])

            self._canvas.create_line(
                *coords,
                fill=color,
                width=2,
                smooth=True,
                tags=(f"line_{component}",)
            )

            # Draw points
            for p in points_sorted:
                self._canvas.create_oval(
                    p.x - 3, p.y - 3, p.x + 3, p.y + 3,
                    fill=color, outline=self._theme_manager.get_color("chart_bg"),
                    tags=(f"point_{component}",)
                )

    def _draw_hover_point(self) -> None:
        """Draw highlight for hovered point."""
        if self._hover_point and self._hover_point.value is not None:
            color = {
                "overall": self._theme_manager.get_color("accent_blue"),
                "left": self._theme_manager.get_color("accent_green"),
                "right": self._theme_manager.get_color("accent_orange"),
                "case": self._theme_manager.get_color("accent_yellow"),
            }.get(self._hover_point.component, "white")

            self._canvas.create_oval(
                self._hover_point.x - 6, self._hover_point.y - 6,
                self._hover_point.x + 6, self._hover_point.y + 6,
                outline=color, width=2, fill="", tags=("hover_highlight",)
            )

    def _adjust_alpha(self, color: str, alpha: float) -> str:
        """Adjust color alpha (simplified for tkinter)."""
        # Tkinter doesn't support alpha, return a lighter version
        return color

    def set_time_range(self, seconds: int) -> None:
        """Set the time range to display."""
        self._max_history_seconds = seconds
        self._refresh_data()

    def destroy(self) -> None:
        """Clean up."""
        self._theme_manager.remove_listener(self._on_theme_change)
        self._hide_tooltip()
        super().destroy()


class MiniBatteryIndicator(ttk.Frame):
    """Compact battery indicator for status bar."""

    def __init__(self, parent, **kwargs) -> None:
        super().__init__(parent, **kwargs)
        self._theme_manager = get_theme_manager()

        self._canvas = tk.Canvas(self, width=60, height=24, highlightthickness=0)
        self._canvas.pack()

        self._overall: Optional[int] = None
        self._charging: Optional[bool] = None

        self._theme_manager.add_listener(self._on_theme_change)
        self._redraw()

    def _on_theme_change(self, theme: str) -> None:
        self._redraw()

    def update_battery(self, overall: Optional[int], charging: Optional[bool] = None) -> None:
        self._overall = overall
        self._charging = charging
        self._redraw()

    def _redraw(self) -> None:
        self._canvas.delete("all")

        colors = self._theme_manager.colors
        bg = colors["bg_secondary"]
        fg = colors["fg_primary"]

        # Battery outline
        self._canvas.create_rectangle(2, 4, 40, 20, outline=fg, width=1)
        self._canvas.create_rectangle(40, 8, 44, 16, fill=fg, outline="")

        if self._overall is not None:
            # Fill level
            fill_width = int(36 * self._overall / 100)
            if self._overall <= 20:
                fill_color = colors["accent_red"]
            elif self._overall <= 50:
                fill_color = colors["accent_yellow"]
            else:
                fill_color = colors["accent_green"]

            self._canvas.create_rectangle(
                4, 6, 4 + fill_width, 18,
                fill=fill_color, outline=""
            )

            # Percentage text
            self._canvas.create_text(
                20, 12, text=f"{self._overall}%",
                fill=fg, font=("Segoe UI", 7), anchor=tk.CENTER
            )

            # Charging indicator
            if self._charging:
                self._canvas.create_text(
                    50, 12, text="⚡",
                    fill=colors["accent_blue"], font=("Segoe UI", 10), anchor=tk.W
                )
        else:
            self._canvas.create_text(
                20, 12, text="N/A",
                fill=colors["fg_muted"], font=("Segoe UI", 8), anchor=tk.CENTER
            )

    def destroy(self) -> None:
        self._theme_manager.remove_listener(self._on_theme_change)
        super().destroy()