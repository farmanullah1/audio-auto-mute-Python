"""
Settings window for Audio Auto-Mute Guardian.
Tabbed dialog with registry-backed persistence.
"""
import logging
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Dict, Any, Optional, Callable

from ..config import get_settings_manager, refresh_config
from .theme import get_theme_manager

logger = logging.getLogger(__name__)


class SettingsWindow:
    """
    Settings dialog with tabbed interface.
    Tabs: General, Audio, Notifications, Advanced
    Persists to Windows Registry (HKCU) with JSON fallback.
    """

    _instance: Optional["SettingsWindow"] = None

    def __new__(cls, *args, **kwargs) -> "SettingsWindow":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(
        self,
        parent: Optional[tk.Widget] = None,
        on_close: Optional[Callable] = None,
        on_autostart_change: Optional[Callable[[bool], None]] = None,
    ) -> None:
        if self._initialized:
            if parent:
                self.show()
            return
        self._initialized = True

        self._parent = parent
        self._on_close = on_close
        self._on_autostart_change = on_autostart_change

        self._settings_mgr = get_settings_manager()
        self._theme_mgr = get_theme_manager()
        self._vars: Dict[str, Any] = {}
        self._widgets: Dict[str, Any] = {}

        self._create_window()
        self._build_ui()
        self._load_current_settings()
        self._theme_mgr.add_listener(self._on_theme_change)

    def _create_window(self) -> None:
        """Create the settings window."""
        self._window = tk.Toplevel(self._parent) if self._parent else tk.Tk()
        self._window.title("Audio Auto-Mute Guardian - Settings")
        self._window.geometry("580x520")
        self._window.minsize(560, 480)
        self._window.resizable(True, True)

        # Center on parent or screen
        if self._parent:
            self._window.transient(self._parent)
            self._window.grab_set()

        self._window.protocol("WM_DELETE_WINDOW", self._on_window_close)

        # Apply theme
        self._theme_mgr.apply_to_tkinter(self._window)

    def _build_ui(self) -> None:
        """Build the tabbed settings UI."""
        # Main container
        main_frame = ttk.Frame(self._window, padding=12)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Notebook for tabs
        self._notebook = ttk.Notebook(main_frame)
        self._notebook.pack(fill=tk.BOTH, expand=True, pady=(0, 12))

        # Create tabs
        self._create_general_tab()
        self._create_audio_tab()
        self._create_notifications_tab()
        self._create_advanced_tab()

        # Button bar
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(fill=tk.X)

        ttk.Button(
            button_frame,
            text="Apply",
            command=self._on_apply,
            style="Accent.TButton"
        ).pack(side=tk.RIGHT, padx=(6, 0))

        ttk.Button(
            button_frame,
            text="Cancel",
            command=self._on_cancel
        ).pack(side=tk.RIGHT)

        ttk.Button(
            button_frame,
            text="Reset to Defaults",
            command=self._on_reset_defaults
        ).pack(side=tk.LEFT)

    def _create_general_tab(self) -> None:
        """Create General settings tab."""
        tab = ttk.Frame(self._notebook, padding=12)
        self._notebook.add(tab, text="General")

        # Earphone Device Name
        ttk.Label(tab, text="Earphone Device Name:").grid(row=0, column=0, sticky=tk.W, pady=4)
        self._vars["earphone_device_name"] = tk.StringVar()
        entry = ttk.Entry(tab, textvariable=self._vars["earphone_device_name"], width=40)
        entry.grid(row=0, column=1, sticky=tk.EW, pady=4, padx=(8, 0))
        ttk.Label(tab, text="Leave empty for auto-detect", font=("Segoe UI", 8)).grid(
            row=1, column=1, sticky=tk.W, padx=(8, 0)
        )

        # Earphone Device ID
        ttk.Label(tab, text="Earphone Device ID (optional):").grid(row=2, column=0, sticky=tk.W, pady=4)
        self._vars["earphone_device_id"] = tk.StringVar()
        entry = ttk.Entry(tab, textvariable=self._vars["earphone_device_id"], width=40)
        entry.grid(row=2, column=1, sticky=tk.EW, pady=4, padx=(8, 0))
        ttk.Label(tab, text="Exact Core Audio Endpoint ID (run --list-devices to find)",
                 font=("Segoe UI", 8)).grid(row=3, column=1, sticky=tk.W, padx=(8, 0))

        # Auto-start
        self._vars["auto_start"] = tk.BooleanVar()
        ttk.Checkbutton(
            tab,
            text="Start automatically on Windows login",
            variable=self._vars["auto_start"],
            command=self._on_autostart_toggle
        ).grid(row=4, column=0, columnspan=2, sticky=tk.W, pady=(12, 4))

        # Theme
        ttk.Label(tab, text="Theme:").grid(row=5, column=0, sticky=tk.W, pady=4)
        self._vars["theme_mode"] = tk.StringVar()
        theme_combo = ttk.Combobox(
            tab, textvariable=self._vars["theme_mode"],
            values=["auto", "light", "dark"], state="readonly", width=15
        )
        theme_combo.grid(row=5, column=1, sticky=tk.W, pady=4, padx=(8, 0))

        tab.columnconfigure(1, weight=1)

    def _create_audio_tab(self) -> None:
        """Create Audio settings tab."""
        tab = ttk.Frame(self._notebook, padding=12)
        self._notebook.add(tab, text="Audio")

        # Mute mode
        self._vars["mute_new_default_only"] = tk.BooleanVar()
        ttk.Checkbutton(
            tab,
            text="Mute only the newly selected default device (recommended)",
            variable=self._vars["mute_new_default_only"]
        ).grid(row=0, column=0, columnspan=2, sticky=tk.W, pady=4)

        self._vars["mute_all_non_earphone_outputs"] = tk.BooleanVar()
        ttk.Checkbutton(
            tab,
            text="Mute ALL active outputs on disconnect (broad protection)",
            variable=self._vars["mute_all_non_earphone_outputs"]
        ).grid(row=1, column=0, columnspan=2, sticky=tk.W, pady=4)

        # Restore on reconnect
        self._vars["restore_on_earphone_reconnect"] = tk.BooleanVar()
        ttk.Checkbutton(
            tab,
            text="Restore previous mute state when earphones reconnect",
            variable=self._vars["restore_on_earphone_reconnect"]
        ).grid(row=2, column=0, columnspan=2, sticky=tk.W, pady=4)

        # Safe volume cap
        ttk.Label(tab, text="Safe Volume Cap (%):").grid(row=3, column=0, sticky=tk.W, pady=4)
        self._vars["safe_volume_cap"] = tk.StringVar()
        spin = ttk.Spinbox(
            tab, textvariable=self._vars["safe_volume_cap"],
            from_=0, to=100, increment=5, width=10
        )
        spin.grid(row=3, column=1, sticky=tk.W, pady=4, padx=(8, 0))
        ttk.Label(tab, text="0 = disabled, caps speaker volume on mute",
                 font=("Segoe UI", 8)).grid(row=4, column=1, sticky=tk.W, padx=(8, 0))

        # Pause media
        self._vars["pause_media_on_disconnect"] = tk.BooleanVar()
        ttk.Checkbutton(
            tab,
            text="Send Media Play/Pause key on disconnect",
            variable=self._vars["pause_media_on_disconnect"]
        ).grid(row=5, column=0, columnspan=2, sticky=tk.W, pady=4)

        # Poll interval
        ttk.Label(tab, text="Poll Interval (seconds):").grid(row=6, column=0, sticky=tk.W, pady=4)
        self._vars["poll_interval"] = tk.StringVar()
        spin = ttk.Spinbox(
            tab, textvariable=self._vars["poll_interval"],
            from_=0.5, to=10.0, increment=0.5, width=10
        )
        spin.grid(row=6, column=1, sticky=tk.W, pady=4, padx=(8, 0))

    def _create_notifications_tab(self) -> None:
        """Create Notifications settings tab."""
        tab = ttk.Frame(self._notebook, padding=12)
        self._notebook.add(tab, text="Notifications")

        # Desktop notifications
        self._vars["notify_on_disconnect"] = tk.BooleanVar()
        ttk.Checkbutton(
            tab,
            text="Show Windows toast notification on disconnect",
            variable=self._vars["notify_on_disconnect"]
        ).grid(row=0, column=0, columnspan=2, sticky=tk.W, pady=4)

        # Battery monitoring
        self._vars["battery_monitoring_enabled"] = tk.BooleanVar()
        ttk.Checkbutton(
            tab,
            text="Enable background earphone battery monitoring",
            variable=self._vars["battery_monitoring_enabled"]
        ).grid(row=1, column=0, columnspan=2, sticky=tk.W, pady=4)

        # Battery check interval
        ttk.Label(tab, text="Battery Check Interval (seconds):").grid(row=2, column=0, sticky=tk.W, pady=4)
        self._vars["battery_check_interval"] = tk.StringVar()
        spin = ttk.Spinbox(
            tab, textvariable=self._vars["battery_check_interval"],
            from_=10, to=300, increment=10, width=10
        )
        spin.grid(row=2, column=1, sticky=tk.W, pady=4, padx=(8, 0))

        # Low battery warning
        self._vars["low_battery_warning_enabled"] = tk.BooleanVar()
        ttk.Checkbutton(
            tab,
            text="Warn when battery is low",
            variable=self._vars["low_battery_warning_enabled"]
        ).grid(row=3, column=0, columnspan=2, sticky=tk.W, pady=4)

        ttk.Label(tab, text="Low Battery Threshold (%):").grid(row=4, column=0, sticky=tk.W, pady=4)
        self._vars["low_battery_threshold"] = tk.StringVar()
        spin = ttk.Spinbox(
            tab, textvariable=self._vars["low_battery_threshold"],
            from_=5, to=50, increment=5, width=10
        )
        spin.grid(row=4, column=1, sticky=tk.W, pady=4, padx=(8, 0))

    def _create_advanced_tab(self) -> None:
        """Create Advanced settings tab."""
        tab = ttk.Frame(self._notebook, padding=12)
        self._notebook.add(tab, text="Advanced")

        # Log level
        ttk.Label(tab, text="Log Level:").grid(row=0, column=0, sticky=tk.W, pady=4)
        self._vars["log_level"] = tk.StringVar()
        combo = ttk.Combobox(
            tab, textvariable=self._vars["log_level"],
            values=["DEBUG", "INFO", "WARNING", "ERROR"], state="readonly", width=15
        )
        combo.grid(row=0, column=1, sticky=tk.W, pady=4, padx=(8, 0))

        # Log file
        ttk.Label(tab, text="Log File (optional):").grid(row=1, column=0, sticky=tk.W, pady=4)
        self._vars["log_file"] = tk.StringVar()
        entry = ttk.Entry(tab, textvariable=self._vars["log_file"], width=40)
        entry.grid(row=1, column=1, sticky=tk.EW, pady=4, padx=(8, 0))
        ttk.Label(tab, text="Leave empty for console only",
                 font=("Segoe UI", 8)).grid(row=2, column=1, sticky=tk.W, padx=(8, 0))

        # Hotkeys info
        ttk.Separator(tab, orient=tk.HORIZONTAL).grid(row=3, column=0, columnspan=2, sticky=tk.EW, pady=12)
        ttk.Label(tab, text="Global Hotkeys (Win+Alt+...):", font=("Segoe UI", 9, "bold")).grid(
            row=4, column=0, columnspan=2, sticky=tk.W, pady=4
        )

        hotkeys = [
            ("M", "Mute speakers"),
            ("U", "Unmute / Restore"),
            ("S", "Show/Hide Dashboard"),
            ("B", "Show Battery Toast"),
        ]

        for i, (key, desc) in enumerate(hotkeys):
            ttk.Label(tab, text=f"Win+Alt+{key}").grid(row=5+i, column=0, sticky=tk.W, pady=2, padx=(20, 0))
            ttk.Label(tab, text=desc).grid(row=5+i, column=1, sticky=tk.W, pady=2, padx=(8, 0))

        ttk.Label(tab, text="Hotkey customization coming in future version",
                 font=("Segoe UI", 8)).grid(row=9, column=0, columnspan=2, sticky=tk.W, pady=(8, 0))

        tab.columnconfigure(1, weight=1)

    def _load_current_settings(self) -> None:
        """Load current settings into form variables."""
        settings = self._settings_mgr.all()

        # General
        self._vars["earphone_device_name"].set(settings.get("earphone_device_name", "") or "")
        self._vars["earphone_device_id"].set(settings.get("earphone_device_id", "") or "")
        self._vars["auto_start"].set(settings.get("auto_start", False))
        self._vars["theme_mode"].set(settings.get("theme_mode", "auto"))

        # Audio
        self._vars["mute_new_default_only"].set(settings.get("mute_new_default_only", True))
        self._vars["mute_all_non_earphone_outputs"].set(settings.get("mute_all_non_earphone_outputs", False))
        self._vars["restore_on_earphone_reconnect"].set(settings.get("restore_on_earphone_reconnect", False))
        self._vars["safe_volume_cap"].set(str(settings.get("safe_volume_cap", 0) or 0))
        self._vars["pause_media_on_disconnect"].set(settings.get("pause_media_on_disconnect", False))
        self._vars["poll_interval"].set(str(settings.get("poll_interval", 1.0)))

        # Notifications
        self._vars["notify_on_disconnect"].set(settings.get("notify_on_disconnect", True))
        self._vars["battery_monitoring_enabled"].set(settings.get("battery_monitoring_enabled", True))
        self._vars["battery_check_interval"].set(str(settings.get("battery_check_interval", 30.0)))
        self._vars["low_battery_warning_enabled"].set(settings.get("low_battery_warning_enabled", True))
        self._vars["low_battery_threshold"].set(str(settings.get("low_battery_threshold", 20)))

        # Advanced
        self._vars["log_level"].set(settings.get("log_level", "INFO"))
        self._vars["log_file"].set(settings.get("log_file", "") or "")

    def _collect_form_data(self) -> Dict[str, Any]:
        """Collect form data into settings dict."""
        def to_bool(var):
            val = var.get()
            if isinstance(val, str):
                return val.lower() in ("true", "1", "yes", "on")
            return bool(val)

        def to_int(var, default=0):
            try:
                val = var.get()
                return int(val) if val else default
            except (ValueError, TypeError):
                return default

        def to_float(var, default=0.0):
            try:
                val = var.get()
                return float(val) if val else default
            except (ValueError, TypeError):
                return default

        def to_str(var):
            val = var.get()
            return val if val else None

        return {
            "earphone_device_name": to_str(self._vars["earphone_device_name"]),
            "earphone_device_id": to_str(self._vars["earphone_device_id"]),
            "auto_start": to_bool(self._vars["auto_start"]),
            "theme_mode": self._vars["theme_mode"].get(),
            "mute_new_default_only": to_bool(self._vars["mute_new_default_only"]),
            "mute_all_non_earphone_outputs": to_bool(self._vars["mute_all_non_earphone_outputs"]),
            "restore_on_earphone_reconnect": to_bool(self._vars["restore_on_earphone_reconnect"]),
            "safe_volume_cap": to_int(self._vars["safe_volume_cap"]) or None,
            "pause_media_on_disconnect": to_bool(self._vars["pause_media_on_disconnect"]),
            "poll_interval": to_float(self._vars["poll_interval"], 1.0),
            "notify_on_disconnect": to_bool(self._vars["notify_on_disconnect"]),
            "battery_monitoring_enabled": to_bool(self._vars["battery_monitoring_enabled"]),
            "battery_check_interval": to_float(self._vars["battery_check_interval"], 30.0),
            "low_battery_warning_enabled": to_bool(self._vars["low_battery_warning_enabled"]),
            "low_battery_threshold": to_int(self._vars["low_battery_threshold"], 20),
            "log_level": self._vars["log_level"].get(),
            "log_file": to_str(self._vars["log_file"]),
        }

    def _on_apply(self) -> None:
        """Apply settings."""
        settings = self._collect_form_data()
        self._settings_mgr.update(settings)
        self._settings_mgr.save()

        # Refresh module-level config
        refresh_config()

        # Notify autostart change
        if self._on_autostart_change:
            self._on_autostart_change(settings["auto_start"])

        logger.info("Settings applied and saved")
        self._show_status("Settings applied successfully")

    def _on_cancel(self) -> None:
        """Cancel and close."""
        self._load_current_settings()  # Reload original
        self._on_window_close()

    def _on_reset_defaults(self) -> None:
        """Reset to defaults."""
        if messagebox.askyesno("Reset Settings", "Reset all settings to defaults?"):
            self._settings_mgr.reset_to_defaults()
            self._settings_mgr.save()
            refresh_config()
            self._load_current_settings()
            self._show_status("Settings reset to defaults")

    def _on_autostart_toggle(self) -> None:
        """Handle auto-start checkbox toggle."""
        enabled = self._vars["auto_start"].get()
        if self._on_autostart_change:
            self._on_autostart_change(enabled)

    def _on_theme_change(self, theme: str) -> None:
        """Handle theme change."""
        self._theme_mgr.apply_to_tkinter(self._window)

    def _on_window_close(self) -> None:
        """Handle window close."""
        self._theme_mgr.remove_listener(self._on_theme_change)
        if self._on_close:
            self._on_close()
        self._window.destroy()
        SettingsWindow._instance = None

    def _show_status(self, message: str) -> None:
        """Show temporary status message."""
        # Could add a status label at bottom
        logger.info(message)

    def show(self) -> None:
        """Show the settings window."""
        if self._window:
            self._window.deiconify()
            self._window.lift()
            self._window.focus_force()

    def hide(self) -> None:
        """Hide the settings window."""
        if self._window:
            self._window.withdraw()

    def is_visible(self) -> bool:
        return self._window and self._window.winfo_exists() and self._window.winfo_viewable()


def create_settings_window(**kwargs) -> SettingsWindow:
    """Factory function to create settings window."""
    return SettingsWindow(**kwargs)