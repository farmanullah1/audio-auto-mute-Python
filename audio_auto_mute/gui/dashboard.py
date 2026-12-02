"""
Main dashboard window for Audio Auto-Mute Guardian.
Displays live status, battery info, and battery history chart.
"""
import logging
import time
import tkinter as tk
from tkinter import ttk
from typing import Optional, Callable, Dict, Any

from ..config import get_settings_manager, refresh_config
from ..audio.callbacks import AudioAutoMuteMonitor
from ..battery.monitor import EarphoneBatteryInfo, get_history_buffer
from .theme import get_theme_manager
from .charts import BatteryChart, MiniBatteryIndicator

logger = logging.getLogger(__name__)


class DashboardWindow:
    """
    Main dashboard window showing:
    - Header with app title, version, status badge
    - Earphones panel: connection, device name, battery levels
    - Default Output panel: current device, status
    - Audio Protection panel: armed/standby/muted, quick actions
    - Battery Monitor panel: live battery history chart
    - Footer: last update time, hotkey hints
    """

    _instance: Optional["DashboardWindow"] = None

    def __new__(cls, *args, **kwargs) -> "DashboardWindow":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(
        self,
        monitor: Optional[AudioAutoMuteMonitor] = None,
        on_close: Optional[Callable] = None,
        on_minimize: Optional[Callable] = None,
        on_mute_toggle: Optional[Callable[[bool], None]] = None,
        on_show_settings: Optional[Callable] = None,
        on_show_battery: Optional[Callable] = None,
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
        self._history_buffer = get_history_buffer()

        self._window: Optional[tk.Toplevel] = None
        self._widgets: Dict[str, Any] = {}
        self._update_job: Optional[str] = None
        self._last_update = 0.0

        # Data state
        self._earphone_connected = False
        self._earphone_name = "Auto-Detect"
        self._battery_info = EarphoneBatteryInfo()
        self._default_device = "None"
        self._default_status = "Inactive"
        self._protection_status = "Standby"
        self._muted = False

        self._create_window()
        self._build_ui()
        self._theme_mgr.add_listener(self._on_theme_change)
        self._start_updates()

    def _create_window(self) -> None:
        """Create the main dashboard window."""
        self._window = tk.Toplevel()
        self._window.title("Audio Auto-Mute Guardian")
        self._window.geometry("700x650")
        self._window.minsize(650, 550)

        # Window icon
        try:
            self._window.iconbitmap(default="")
        except Exception:
            pass

        self._window.protocol("WM_DELETE_WINDOW", self._on_window_close)

        # Apply theme
        self._theme_mgr.apply_to_tkinter(self._window)

        # Bind minimize event
        self._window.bind("<Unmap>", self._on_minimize_event)

    def _build_ui(self) -> None:
        """Build the dashboard UI."""
        # Main container with padding
        main = ttk.Frame(self._window, padding=12)
        main.pack(fill=tk.BOTH, expand=True)

        # Header
        self._build_header(main)

        # Content area with scrollbar
        canvas = tk.Canvas(main, highlightthickness=0)
        scrollbar = ttk.Scrollbar(main, orient=tk.VERTICAL, command=canvas.yview)
        content = ttk.Frame(canvas)

        content.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        canvas.create_window((0, 0), window=content, anchor=tk.NW)
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Bind mousewheel
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-e.delta/120), "units"))

        # Panels
        self._build_earphones_panel(content)
        self._build_default_output_panel(content)
        self._build_audio_protection_panel(content)
        self._build_battery_monitor_panel(content)

        # Footer
        self._build_footer(main)

    def _build_header(self, parent) -> None:
        """Build header with title and status badge."""
        header = ttk.Frame(parent)
        header.pack(fill=tk.X, pady=(0, 12))

        # Title
        title_frame = ttk.Frame(header)
        title_frame.pack(side=tk.LEFT)

        ttk.Label(
            title_frame,
            text="Audio Auto-Mute Guardian",
            font=("Segoe UI", 16, "bold")
        ).pack(anchor=tk.W)

        ttk.Label(
            title_frame,
            text="v1.0.0  •  Windows Audio Protection",
            font=("Segoe UI", 9),
            foreground=self._theme_mgr.get_color("fg_secondary")
        ).pack(anchor=tk.W)

        # Status badge
        self._widgets["status_badge"] = ttk.Label(
            header,
            text="● STANDBY",
            font=("Segoe UI", 11, "bold"),
            padding=(12, 6),
            style="Status.TLabel"
        )
        self._widgets["status_badge"].pack(side=tk.RIGHT, padx=8)

        # Configure status label styles
        style = ttk.Style()
        style.configure("Status.Armed.TLabel", background=self._theme_mgr.get_color("accent_green"), foreground="white")
        style.configure("Status.Standby.TLabel", background=self._theme_mgr.get_color("fg_muted"), foreground="white")
        style.configure("Status.Muted.TLabel", background=self._theme_mgr.get_color("accent_red"), foreground="white")

    def _build_earphones_panel(self, parent) -> None:
        """Build earphones status panel."""
        panel = ttk.LabelFrame(parent, text="Earphones", padding=12)
        panel.pack(fill=tk.X, pady=(0, 8))

        # Connection status row
        row = ttk.Frame(panel)
        row.pack(fill=tk.X, pady=2)

        ttk.Label(row, text="Connection:", width=18, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["earphone_conn"] = ttk.Label(row, text="Disconnected", font=("Segoe UI", 9, "bold"))
        self._widgets["earphone_conn"].pack(side=tk.LEFT, padx=8)

        # Device name row
        row = ttk.Frame(panel)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text="Device:", width=18, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["earphone_name"] = ttk.Label(row, text="Auto-Detect")
        self._widgets["earphone_name"].pack(side=tk.LEFT, padx=8)

        # Battery levels
        battery_frame = ttk.Frame(panel)
        battery_frame.pack(fill=tk.X, pady=(8, 0))

        self._battery_labels = {}
        for label_text, key in [
            ("Left Earbud", "left"),
            ("Right Earbud", "right"),
            ("Charging Case", "case"),
            ("Overall", "overall"),
        ]:
            row = ttk.Frame(battery_frame)
            row.pack(fill=tk.X, pady=1)
            ttk.Label(row, text=f"{label_text}:", width=18, anchor=tk.W).pack(side=tk.LEFT)
            lbl = ttk.Label(row, text="Not available", font=("Consolas", 9))
            lbl.pack(side=tk.LEFT, padx=8)
            self._battery_labels[key] = lbl

        # Charging status
        self._widgets["charging_frame"] = ttk.Frame(panel)
        self._widgets["charging_frame"].pack(fill=tk.X, pady=(8, 0))
        self._charging_labels = {}
        for label_text, key in [
            ("Left", "charging_left"),
            ("Right", "charging_right"),
            ("Case", "charging_case"),
            ("Overall", "charging_overall"),
        ]:
            row = ttk.Frame(self._widgets["charging_frame"])
            row.pack(fill=tk.X, pady=1)
            ttk.Label(row, text=f"{label_text} Charging:", width=18, anchor=tk.W).pack(side=tk.LEFT)
            lbl = ttk.Label(row, text="N/A", font=("Consolas", 9))
            lbl.pack(side=tk.LEFT, padx=8)
            self._charging_labels[key] = lbl

    def _build_default_output_panel(self, parent) -> None:
        """Build default output device panel."""
        panel = ttk.LabelFrame(parent, text="Default Output", padding=12)
        panel.pack(fill=tk.X, pady=(0, 8))

        row = ttk.Frame(panel)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text="Device:", width=18, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["default_device"] = ttk.Label(row, text="None")
        self._widgets["default_device"].pack(side=tk.LEFT, padx=8)

        row = ttk.Frame(panel)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text="Status:", width=18, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["default_status"] = ttk.Label(row, text="Inactive")
        self._widgets["default_status"].pack(side=tk.LEFT, padx=8)

    def _build_audio_protection_panel(self, parent) -> None:
        """Build audio protection panel with quick actions."""
        panel = ttk.LabelFrame(parent, text="Audio Protection", padding=12)
        panel.pack(fill=tk.X, pady=(0, 8))

        # Status row
        row = ttk.Frame(panel)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text="Status:", width=18, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["protection_status"] = ttk.Label(row, text="Standby", font=("Segoe UI", 9, "bold"))
        self._widgets["protection_status"].pack(side=tk.LEFT, padx=8)

        # Mute on disconnect
        row = ttk.Frame(panel)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text="Mute on Disconnect:", width=18, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["mute_disconnect"] = ttk.Label(row, text="Enabled")
        self._widgets["mute_disconnect"].pack(side=tk.LEFT, padx=8)

        # Desktop notification
        row = ttk.Frame(panel)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text="Notifications:", width=18, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["notifications"] = ttk.Label(row, text="Enabled")
        self._widgets["notifications"].pack(side=tk.LEFT, padx=8)

        # Safe volume cap
        row = ttk.Frame(panel)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text="Safe Volume Cap:", width=18, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["safe_volume"] = ttk.Label(row, text="Disabled")
        self._widgets["safe_volume"].pack(side=tk.LEFT, padx=8)

        # Quick action buttons
        btn_frame = ttk.Frame(panel)
        btn_frame.pack(fill=tk.X, pady=(12, 0))

        self._widgets["btn_mute"] = ttk.Button(
            btn_frame,
            text="Mute Speakers",
            command=self._on_mute_click,
            style="Danger.TButton"
        )
        self._widgets["btn_mute"].pack(side=tk.LEFT, padx=(0, 6))

        self._widgets["btn_unmute"] = ttk.Button(
            btn_frame,
            text="Unmute / Restore",
            command=self._on_unmute_click,
            style="Success.TButton"
        )
        self._widgets["btn_unmute"].pack(side=tk.LEFT, padx=6)

        self._widgets["btn_settings"] = ttk.Button(
            btn_frame,
            text="Settings",
            command=self._on_settings_click,
        )
        self._widgets["btn_settings"].pack(side=tk.RIGHT)

    def _build_battery_monitor_panel(self, parent) -> None:
        """Build battery monitor panel with chart."""
        panel = ttk.LabelFrame(parent, text="Battery Monitor", padding=12)
        panel.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        # Status row
        row = ttk.Frame(panel)
        row.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(row, text="Status:", width=18, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["battery_status"] = ttk.Label(row, text="Active")
        self._widgets["battery_status"].pack(side=tk.LEFT, padx=8)

        ttk.Label(row, text="Refresh Interval:", width=18, anchor=tk.W).pack(side=tk.LEFT)
        self._widgets["battery_interval"] = ttk.Label(row, text="30 seconds")
        self._widgets["battery_interval"].pack(side=tk.LEFT, padx=8)

        # Time range selector
        ttk.Label(row, text="View:", anchor=tk.E).pack(side=tk.RIGHT, padx=(0, 4))
        self._widgets["time_range"] = ttk.Combobox(
            row, values=["1 Hour", "6 Hours", "24 Hours"], state="readonly", width=10
        )
        self._widgets["time_range"].set("1 Hour")
        self._widgets["time_range"].pack(side=tk.RIGHT)
        self._widgets["time_range"].bind("<<ComboboxSelected>>", self._on_time_range_change)

        # Chart
        self._chart = BatteryChart(panel, width=640, height=220)
        self._chart.pack(fill=tk.BOTH, expand=True)

    def _build_footer(self, parent) -> None:
        """Build footer with last update and hotkey hints."""
        footer = ttk.Frame(parent)
        footer.pack(fill=tk.X, pady=(8, 0))

        self._widgets["last_update"] = ttk.Label(
            footer,
            text="Last updated: Never",
            font=("Segoe UI", 8),
            foreground=self._theme_mgr.get_color("fg_muted")
        )
        self._widgets["last_update"].pack(side=tk.LEFT)

        hotkey_text = "Win+Alt+M: Mute  |  Win+Alt+U: Unmute  |  Win+Alt+S: Toggle Dashboard  |  Win+Alt+B: Battery"
        ttk.Label(
            footer,
            text=hotkey_text,
            font=("Segoe UI", 8),
            foreground=self._theme_mgr.get_color("fg_muted")
        ).pack(side=tk.RIGHT)

    def _on_theme_change(self, theme: str) -> None:
        """Handle theme change."""
        self._theme_mgr.apply_to_tkinter(self._window)
        self._update_status_badge()

    def _start_updates(self) -> None:
        """Start periodic UI updates."""
        self._update_ui()
        self._update_job = self._window.after(1000, self._start_updates)

    def _update_ui(self) -> None:
        """Update UI with latest data from monitor."""
        if not self._monitor:
            return

        try:
            # Get current state from monitor
            earphone_active = False
            if self._monitor.tracked_earphone_id:
                from ..audio.devices import is_device_active
                earphone_active = is_device_active(self._monitor.enumerator, self._monitor.tracked_earphone_id)

            # Update earphone connection
            if earphone_active != self._earphone_connected:
                self._earphone_connected = earphone_active
                self._update_earphone_connection()

            # Update earphone name
            if self._monitor.tracked_earphone_name and self._monitor.tracked_earphone_name != self._earphone_name:
                self._earphone_name = self._monitor.tracked_earphone_name
                self._widgets["earphone_name"].config(text=self._earphone_name)

            # Update battery info
            battery_info = self._monitor.battery_info
            if battery_info != self._battery_info:
                self._battery_info = battery_info
                self._update_battery_display()

            # Update default output
            from ..audio.devices import get_default_render_device
            def_id, def_name = get_default_render_device(self._monitor.enumerator)
            if def_name and def_name != self._default_device:
                self._default_device = def_name or "None"
                self._widgets["default_device"].config(text=self._default_device)
            if def_id:
                status = "Active" if def_id else "Inactive"
                if status != self._default_status:
                    self._default_status = status
                    self._widgets["default_status"].config(text=status)

            # Update protection status
            protection = "Armed" if self._monitor.was_earphone_active_or_default else "Standby"
            if self._muted:
                protection = "Muted"
            if protection != self._protection_status:
                self._protection_status = protection
                self._update_protection_status()

            # Update settings display
            self._widgets["mute_disconnect"].config(text="Enabled" if self._monitor.mute_new_default_only else "Disabled")
            self._widgets["notifications"].config(text="Enabled" if self._monitor.notify_on_disconnect else "Disabled")
            safe_vol = self._monitor.safe_volume_cap
            self._widgets["safe_volume"].config(text=f"{safe_vol}%" if safe_vol else "Disabled")
            self._widgets["battery_status"].config(text="Active" if self._monitor.battery_monitoring_enabled else "Disabled")
            self._widgets["battery_interval"].config(text=f"{int(self._monitor.battery_check_interval)} seconds")

            # Update timestamp
            self._last_update = time.time()
            self._widgets["last_update"].config(text=f"Last updated: {time.strftime('%H:%M:%S')}")

        except Exception as e:
            logger.debug("Dashboard update error: %s", e)

    def _update_earphone_connection(self) -> None:
        """Update earphone connection display."""
        if self._earphone_connected:
            self._widgets["earphone_conn"].config(text="Connected", foreground=self._theme_mgr.get_color("accent_green"))
        else:
            self._widgets["earphone_conn"].config(text="Disconnected", foreground=self._theme_mgr.get_color("accent_red"))

    def _update_battery_display(self) -> None:
        """Update battery level labels."""
        b = self._battery_info

        for key, lbl in self._battery_labels.items():
            val = getattr(b, key)
            lbl.config(text=b.format_percentage(val))

        # Charging status
        has_charging = any(getattr(b, k) is not None for k in ["charging_left", "charging_right", "charging_case", "charging_overall"])
        if has_charging:
            self._widgets["charging_frame"].pack(fill=tk.X, pady=(8, 0), before=None)
            for key, lbl in self._charging_labels.items():
                val = getattr(b, key)
                lbl.config(text=b.format_charging(val))
        else:
            self._widgets["charging_frame"].pack_forget()

    def _update_protection_status(self) -> None:
        """Update protection status badge and button states."""
        badge = self._widgets["status_badge"]
        status_lbl = self._widgets["protection_status"]

        if self._protection_status == "Armed":
            badge.config(text="● ARMED", style="Status.Armed.TLabel")
            status_lbl.config(text="Armed", foreground=self._theme_mgr.get_color("accent_green"))
            self._widgets["btn_mute"].config(state=tk.NORMAL)
            self._widgets["btn_unmute"].config(state=tk.DISABLED)
        elif self._protection_status == "Muted":
            badge.config(text="● MUTED", style="Status.Muted.TLabel")
            status_lbl.config(text="Muted", foreground=self._theme_mgr.get_color("accent_red"))
            self._widgets["btn_mute"].config(state=tk.DISABLED)
            self._widgets["btn_unmute"].config(state=tk.NORMAL)
        else:
            badge.config(text="● STANDBY", style="Status.Standby.TLabel")
            status_lbl.config(text="Standby", foreground=self._theme_mgr.get_color("fg_muted"))
            self._widgets["btn_mute"].config(state=tk.NORMAL)
            self._widgets["btn_unmute"].config(state=tk.DISABLED)

    def _update_status_badge(self) -> None:
        """Refresh status badge style."""
        self._update_protection_status()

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

    def _on_time_range_change(self, event) -> None:
        """Handle time range combobox change."""
        selection = self._widgets["time_range"].get()
        seconds = {"1 Hour": 3600, "6 Hours": 21600, "24 Hours": 86400}.get(selection, 3600)
        self._chart.set_time_range(seconds)

    def _on_minimize_event(self, event) -> None:
        """Handle window minimize."""
        if event.widget == self._window and self._on_minimize:
            # Check if actually minimized (not just obscured)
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
        """Show the dashboard window."""
        if self._window:
            self._window.deiconify()
            self._window.lift()
            self._window.focus_force()

    def hide(self) -> None:
        """Hide the dashboard window (minimize to tray)."""
        if self._window:
            self._window.withdraw()

    def is_visible(self) -> bool:
        return self._window and self._window.winfo_exists() and self._window.winfo_viewable()

    def destroy(self) -> None:
        """Clean up and destroy."""
        if self._update_job:
            self._window.after_cancel(self._update_job)
        self._theme_mgr.remove_listener(self._on_theme_change)
        if self._window:
            self._window.destroy()
        DashboardWindow._instance = None


def create_dashboard_window(**kwargs) -> DashboardWindow:
    """Factory function to create dashboard window."""
    return DashboardWindow(**kwargs)