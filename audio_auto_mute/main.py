#!/usr/bin/env python3
"""
Audio Auto-Mute Guardian - Unified Entry Point.

Supports multiple modes:
- --gui (default when installed): System tray + dashboard
- --cli: Console mode (original behavior)
- --no-tray: Dashboard only (no system tray)
"""
import argparse
import comtypes
import signal
import sys
import threading
import logging
from typing import Optional

from .config import (
    get_settings_manager,
    refresh_config,
    EARPHONE_DEVICE_NAME,
    EARPHONE_DEVICE_ID,
    MUTE_NEW_DEFAULT_ONLY,
    MUTE_ALL_NON_EARPHONE_OUTPUTS,
    RESTORE_ON_EARPHONE_RECONNECT,
    PAUSE_MEDIA_ON_DISCONNECT,
    NOTIFY_ON_DISCONNECT,
    SAFE_VOLUME_CAP,
    BATTERY_MONITORING_ENABLED,
    BATTERY_CHECK_INTERVAL,
    LOW_BATTERY_WARNING_ENABLED,
    LOW_BATTERY_THRESHOLD,
    LOG_LEVEL,
    LOG_FILE,
    POLL_INTERVAL,
    COINIT_MULTITHREADED,
)
from .logger import setup_logger
from .audio import AudioAutoMuteMonitor
from .battery import query_bluetooth_battery, print_battery_summary
from .audio.devices import print_devices_summary
from .audio.mute import run_test_mute


# GUI imports (lazy-loaded to avoid import errors in CLI mode)
_DASHBOARD_AVAILABLE = False
_TRAY_AVAILABLE = False
_HOTKEYS_AVAILABLE = False

def _try_import_gui() -> bool:
    """Try to import GUI modules."""
    global _DASHBOARD_AVAILABLE, _TRAY_AVAILABLE, _HOTKEYS_AVAILABLE
    try:
        from .gui.dashboard import DashboardWindow
        from .gui.tray import TrayIcon, TrayState
        from .gui.hotkeys import HotkeyManager
        from .gui.settings import SettingsWindow
        _DASHBOARD_AVAILABLE = True
        _TRAY_AVAILABLE = True
        _HOTKEYS_AVAILABLE = True
        return True
    except ImportError as e:
        logging.debug("GUI modules not available: %s", e)
        return False


class GUIApplication:
    """GUI application coordinator."""

    def __init__(self, args) -> None:
        self.args = args
        self.logger = logging.getLogger("AudioAutoMute.GUI")
        self.monitor: Optional[AudioAutoMuteMonitor] = None
        self.dashboard = None
        self.tray = None
        self.hotkeys = None
        self.settings_window = None
        self.shutdown_event = threading.Event()

        # State
        self._muted = False
        self._dashboard_visible = True

    def run(self) -> int:
        """Run the GUI application."""
        if not _try_import_gui():
            self.logger.error("GUI dependencies not available. Install with: pip install -e .[gui]")
            return 1

        # Import GUI modules
        from .gui.dashboard import DashboardWindow
        from .gui.tray import TrayIcon, TrayState
        from .gui.hotkeys import HotkeyManager
        from .gui.settings import SettingsWindow

        # Initialize COM (handle case where already initialized)
        try:
            comtypes.CoInitializeEx(COINIT_MULTITHREADED)
        except OSError as e:
            if "Cannot change thread mode" in str(e):
                self.logger.debug("COM already initialized in different mode, continuing")
            else:
                raise

        # Create monitor
        self.monitor = AudioAutoMuteMonitor(
            earphone_name=EARPHONE_DEVICE_NAME,
            earphone_id=EARPHONE_DEVICE_ID,
            mute_new_default_only=MUTE_NEW_DEFAULT_ONLY,
            mute_all_non_earphone=MUTE_ALL_NON_EARPHONE_OUTPUTS,
            restore_on_reconnect=RESTORE_ON_EARPHONE_RECONNECT,
            pause_media=PAUSE_MEDIA_ON_DISCONNECT,
            notify_on_disconnect=NOTIFY_ON_DISCONNECT,
            safe_volume_cap=SAFE_VOLUME_CAP,
            battery_monitoring_enabled=BATTERY_MONITORING_ENABLED,
            battery_check_interval=BATTERY_CHECK_INTERVAL,
            low_battery_warning_enabled=LOW_BATTERY_WARNING_ENABLED,
            low_battery_threshold=LOW_BATTERY_THRESHOLD,
            logger=self.logger,
        )

        self.monitor.initialize_state()
        self.monitor.register_callbacks()

        # Create dashboard
        self.dashboard = DashboardWindow(
            monitor=self.monitor,
            on_close=self._on_dashboard_close,
            on_minimize=self._on_dashboard_minimize,
            on_mute_toggle=self._on_mute_toggle,
            on_show_settings=self._show_settings,
            on_show_battery=self._show_battery_toast,
        )

        # Create tray icon
        self.tray = TrayIcon(
            on_show_dashboard=self._show_dashboard,
            on_hide_dashboard=self._hide_dashboard,
            on_toggle_mute=self._on_mute_toggle,
            on_open_settings=self._show_settings,
            on_toggle_autostart=self._on_autostart_toggle,
            on_exit=self._on_exit,
            on_show_battery=self._show_battery_toast,
        )

        # Create hotkey manager
        self.hotkeys = HotkeyManager()
        self._register_default_hotkeys()

        # Initial state sync
        earphone_active = self.monitor.was_earphone_active_or_default
        self.dashboard.set_earphone_connected(earphone_active)
        self.tray.set_earphone_connected(earphone_active)

        if self._muted:
            self.dashboard.set_muted(True)
            self.tray.set_state(TrayState.MUTED)

        # Show dashboard at startup (per user preference)
        self.dashboard.show()
        self._dashboard_visible = True
        self.tray.set_dashboard_visible(True)

        # Start tray
        self.tray.run()

        # Setup signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        # Win32 console handler
        try:
            import ctypes
            from ctypes import wintypes
            HandlerRoutine = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
            def win_console_ctrl_handler(ctrl_type):
                self.logger.info("Windows console event received (code=%d). Initiating clean shutdown...", ctrl_type)
                self.shutdown_event.set()
                return True
            _console_ctrl_handler = HandlerRoutine(win_console_ctrl_handler)
            ctypes.windll.kernel32.SetConsoleCtrlHandler(_console_ctrl_handler, True)
        except Exception as e:
            self.logger.debug("Console handler note: %s", e)

        self.logger.info("Audio Auto-Mute Guardian GUI started")

        # Run tkinter main loop
        try:
            if self.dashboard._window:
                self.dashboard._window.mainloop()
        except KeyboardInterrupt:
            pass

        self._cleanup()
        return 0

    def _register_default_hotkeys(self) -> None:
        """Register default global hotkeys."""
        if not self.hotkeys:
            return

        self.hotkeys.register_hotkey("mute", "win+alt+m", self._hotkey_mute)
        self.hotkeys.register_hotkey("unmute", "win+alt+u", self._hotkey_unmute)
        self.hotkeys.register_hotkey("show_dashboard", "win+alt+s", self._hotkey_toggle_dashboard)
        self.hotkeys.register_hotkey("battery_toast", "win+alt+b", self._show_battery_toast)

    def _hotkey_mute(self) -> None:
        """Hotkey: Mute speakers."""
        self._on_mute_toggle(True)

    def _hotkey_unmute(self) -> None:
        """Hotkey: Unmute speakers."""
        self._on_mute_toggle(False)

    def _hotkey_toggle_dashboard(self) -> None:
        """Hotkey: Toggle dashboard visibility."""
        if self._dashboard_visible:
            self._hide_dashboard()
        else:
            self._show_dashboard()

    def _on_mute_toggle(self, muted: bool) -> None:
        """Handle mute toggle from dashboard/tray/hotkey."""
        self._muted = muted
        if self.dashboard:
            self.dashboard.set_muted(muted)
        if self.tray:
            if muted:
                from .gui.tray import TrayState
                self.tray.set_state(TrayState.MUTED)
            else:
                self.tray.set_earphone_connected(self.monitor.was_earphone_active_or_default)

    def _show_dashboard(self) -> None:
        """Show dashboard window."""
        if self.dashboard and not self._dashboard_visible:
            self.dashboard.show()
            self._dashboard_visible = True
            if self.tray:
                self.tray.set_dashboard_visible(True)

    def _hide_dashboard(self) -> None:
        """Hide dashboard window (minimize to tray)."""
        if self.dashboard and self._dashboard_visible:
            self.dashboard.hide()
            self._dashboard_visible = False
            if self.tray:
                self.tray.set_dashboard_visible(False)

    def _on_dashboard_close(self) -> None:
        """Handle dashboard close button."""
        self._hide_dashboard()

    def _on_dashboard_minimize(self) -> None:
        """Handle dashboard minimize."""
        self._hide_dashboard()

    def _show_settings(self) -> None:
        """Show settings window."""
        if not self.settings_window:
            from .gui.settings import SettingsWindow
            self.settings_window = SettingsWindow(
                parent=self.dashboard._window if self.dashboard else None,
                on_close=self._on_settings_close,
                on_autostart_change=self._on_autostart_change,
            )
        else:
            self.settings_window.show()

    def _on_settings_close(self) -> None:
        """Handle settings window close."""
        self.settings_window = None

    def _on_settings_change(self) -> None:
        """Handle settings change - refresh monitor config."""
        refresh_config()
        if self.monitor:
            # Reconfigure monitor with new settings
            pass

    def _on_autostart_change(self, enabled: bool) -> None:
        """Handle auto-start toggle."""
        settings = get_settings_manager()
        settings.set("auto_start", enabled)
        settings.save()
        if self.tray:
            self.tray.set_auto_start(enabled)

    def _on_autostart_toggle(self, enabled: bool) -> None:
        """Handle auto-start toggle from tray."""
        self._on_autostart_change(enabled)

    def _show_battery_toast(self) -> None:
        """Show battery status toast notification."""
        if self.monitor:
            battery = self.monitor.battery_info
            from .notifications import show_desktop_notification
            show_desktop_notification(
                "Earphone Battery",
                battery.summary_str(),
                self.logger
            )

    def _on_exit(self) -> None:
        """Handle exit from tray menu."""
        self.shutdown_event.set()
        if self.dashboard and self.dashboard._window:
            self.dashboard._window.quit()

    def _signal_handler(self, signum, frame) -> None:
        """Handle interrupt signals."""
        self.logger.info("Interrupt signal received (%s). Initiating clean shutdown...", signum)
        self.shutdown_event.set()
        if self.dashboard and self.dashboard._window:
            self.dashboard._window.quit()

    def _cleanup(self) -> None:
        """Clean up resources."""
        self.logger.info("Cleaning up resources...")

        if self.hotkeys:
            self.hotkeys.stop()

        if self.tray:
            self.tray.stop()

        if self.dashboard:
            self.dashboard.destroy()

        if self.monitor:
            self.monitor.unregister_callbacks()

        comtypes.CoUninitialize()

        self.logger.info("Audio monitor stopped. Process exiting.")


def run_cli_mode(args) -> int:
    """Run in CLI mode (original console behavior)."""
    logger = setup_logger(LOG_LEVEL, LOG_FILE)

    # Handle sub-commands that don't need monitor
    if args.list_devices:
        print_devices_summary()
        return 0

    if args.test_mute:
        return run_test_mute()

    if args.battery:
        info = query_bluetooth_battery(target_names=EARPHONE_DEVICE_NAME, logger=logger)
        print_battery_summary(info, str(EARPHONE_DEVICE_NAME) if EARPHONE_DEVICE_NAME else None)
        return 0

    # Initialize COM
    comtypes.CoInitializeEx(COINIT_MULTITHREADED)

    # CLI overrides
    effective_name = args.device if args.device is not None else EARPHONE_DEVICE_NAME
    effective_id = args.device_id if args.device_id is not None else EARPHONE_DEVICE_ID
    effective_restore = True if args.restore else RESTORE_ON_EARPHONE_RECONNECT
    effective_pause = True if args.pause_media else PAUSE_MEDIA_ON_DISCONNECT
    effective_notify = False if args.no_notify else (True if args.notify else NOTIFY_ON_DISCONNECT)
    effective_safe_vol = args.safe_volume if args.safe_volume is not None else SAFE_VOLUME_CAP
    effective_mute_all = True if args.mute_all else MUTE_ALL_NON_EARPHONE_OUTPUTS
    effective_battery_enabled = False if args.no_battery else BATTERY_MONITORING_ENABLED
    effective_battery_interval = args.battery_interval if args.battery_interval is not None else BATTERY_CHECK_INTERVAL
    effective_log_level = "DEBUG" if args.debug else (args.log_level if args.log_level else LOG_LEVEL)
    effective_log_file = args.log_file if args.log_file is not None else LOG_FILE

    # Re-setup logger with CLI overrides
    logger = setup_logger(effective_log_level, effective_log_file)

    monitor = AudioAutoMuteMonitor(
        earphone_name=effective_name,
        earphone_id=effective_id,
        mute_new_default_only=MUTE_NEW_DEFAULT_ONLY,
        mute_all_non_earphone=effective_mute_all,
        restore_on_reconnect=effective_restore,
        pause_media=effective_pause,
        notify_on_disconnect=effective_notify,
        safe_volume_cap=effective_safe_vol,
        battery_monitoring_enabled=effective_battery_enabled,
        battery_check_interval=effective_battery_interval,
        low_battery_warning_enabled=LOW_BATTERY_WARNING_ENABLED,
        low_battery_threshold=LOW_BATTERY_THRESHOLD,
        logger=logger,
    )

    monitor.initialize_state()
    monitor.register_callbacks()

    print("\n" + monitor.format_status_display() + "\n")

    shutdown_event = threading.Event()

    def signal_handler(signum, frame):
        logger.info("Interrupt signal received (%s). Initiating clean shutdown...", signum)
        shutdown_event.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        import ctypes
        from ctypes import wintypes
        HandlerRoutine = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
        def win_console_ctrl_handler(ctrl_type):
            logger.info("Windows console event received (code=%d). Initiating clean shutdown...", ctrl_type)
            shutdown_event.set()
            return True
        _console_ctrl_handler = HandlerRoutine(win_console_ctrl_handler)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(_console_ctrl_handler, True)
    except Exception as e:
        logger.debug("Console handler note: %s", e)

    logger.info("Audio Auto-Mute Guardian is running. Waiting for events...")

    try:
        while not shutdown_event.is_set():
            if shutdown_event.wait(timeout=POLL_INTERVAL):
                break
            monitor.heartbeat_check()
    except (KeyboardInterrupt, SystemExit):
        logger.info("KeyboardInterrupt detected.")
    finally:
        print("\nStopping audio monitor...")
        print("Cleaning up resources...")
        monitor.unregister_callbacks()
        comtypes.CoUninitialize()
        print("Audio monitor stopped cleanly.")
        logger.info("Audio monitor stopped. Process exiting.")

    return 0


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Windows Audio Auto-Mute Guardian: Mutes speakers when wireless earphones disconnect."
    )

    # Mode selection
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Run with system tray and dashboard GUI (default when installed)"
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Run in console/CLI mode"
    )
    parser.add_argument(
        "--no-tray",
        action="store_true",
        help="Run dashboard without system tray"
    )

    # Existing CLI arguments
    parser.add_argument("--list-devices", action="store_true", help="List audio endpoints, then exit")
    parser.add_argument("--test-mute", action="store_true", help="Test mute on default device, then exit")
    parser.add_argument("--device", type=str, default=None, help="Override earphone device name")
    parser.add_argument("--device-id", type=str, default=None, help="Override earphone device ID")
    parser.add_argument("--restore", action="store_true", help="Enable restore on reconnect")
    parser.add_argument("--pause-media", action="store_true", help="Send media pause on disconnect")
    parser.add_argument("--notify", action="store_true", help="Enable desktop notifications")
    parser.add_argument("--no-notify", action="store_true", help="Disable desktop notifications")
    parser.add_argument("--safe-volume", type=int, default=None, help="Safe volume cap percentage")
    parser.add_argument("--mute-all", action="store_true", help="Mute all outputs on disconnect")
    parser.add_argument("--battery", action="store_true", help="Query battery, then exit")
    parser.add_argument("--no-battery", action="store_true", help="Disable battery monitoring")
    parser.add_argument("--battery-interval", type=float, default=None, help="Battery check interval")
    parser.add_argument("--log-level", type=str, default=None, choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    parser.add_argument("--debug", action="store_true", help="Shortcut for --log-level DEBUG")
    parser.add_argument("--log-file", type=str, default=None, help="Log file path")

    args = parser.parse_args()

    # Determine mode
    # Default to GUI if --gui specified, or if no CLI-specific args given and not --cli
    cli_args = any([
        args.list_devices, args.test_mute, args.battery,
        args.device, args.device_id, args.restore, args.pause_media,
        args.notify, args.no_notify, args.safe_volume, args.mute_all,
        args.no_battery, args.battery_interval, args.log_level, args.debug, args.log_file
    ])

    if args.cli or (cli_args and not args.gui):
        return run_cli_mode(args)
    else:
        # GUI mode
        if not _try_import_gui():
            print("GUI dependencies not installed. Run: pip install -e .[gui]")
            print("Falling back to CLI mode...")
            return run_cli_mode(args)

        app = GUIApplication(args)
        return app.run()


if __name__ == "__main__":
    sys.exit(main())