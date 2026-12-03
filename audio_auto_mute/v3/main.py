#!/usr/bin/env python3
"""
Audio Auto-Mute Guardian v3 - Unified Entry Point.

Supports multiple modes:
- --gui (default when installed): Modern CustomTkinter system tray + dashboard
- --cli: Console mode (original behavior, uses v2 core)
- --service: Run as Windows background service
- --no-tray: Dashboard only (no system tray)
"""
from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading

import comtypes

from ..audio import AudioAutoMuteMonitor
from ..audio.devices import print_devices_summary
from ..audio.mute import run_test_mute
from ..battery import print_battery_summary, query_bluetooth_battery
from ..config import (
    BATTERY_CHECK_INTERVAL,
    BATTERY_MONITORING_ENABLED,
    COINIT_MULTITHREADED,
    EARPHONE_DEVICE_ID,
    EARPHONE_DEVICE_NAME,
    LOG_FILE,
    LOG_LEVEL,
    LOW_BATTERY_THRESHOLD,
    LOW_BATTERY_WARNING_ENABLED,
    MUTE_ALL_NON_EARPHONE_OUTPUTS,
    MUTE_NEW_DEFAULT_ONLY,
    NOTIFY_ON_DISCONNECT,
    PAUSE_MEDIA_ON_DISCONNECT,
    POLL_INTERVAL,
    RESTORE_ON_EARPHONE_RECONNECT,
    SAFE_VOLUME_CAP,
    get_settings_manager,
)
from ..logger import setup_logger
from .i18n import _, get_available_languages, setup_i18n

# GUI imports (lazy-loaded to avoid import errors in CLI/service mode)
_DASHBOARD_V3_AVAILABLE = False
_TRAY_V3_AVAILABLE = False
_HOTKEYS_V3_AVAILABLE = False

def _try_import_gui_v3() -> bool:
    """Try to import v3 GUI modules."""
    global _DASHBOARD_V3_AVAILABLE, _TRAY_V3_AVAILABLE, _HOTKEYS_V3_AVAILABLE
    try:
        from .v3.dashboard_v3 import DashboardWindowV3
        from .v3.hotkeys_v3 import HotkeyManagerV3
        from .v3.settings_v3 import SettingsWindowV3
        from .v3.tray_v3 import TrayIconV3, TrayStateV3
        _DASHBOARD_V3_AVAILABLE = True
        _TRAY_V3_AVAILABLE = True
        _HOTKEYS_V3_AVAILABLE = True
        return True
    except ImportError as e:
        logging.debug("v3 GUI modules not available: %s", e)
        return False


class GUIApplicationV3:
    """v3 GUI application coordinator with CustomTkinter."""

    def __init__(self, args) -> None:
        self.args = args
        self.logger = logging.getLogger("AudioAutoMute.GUI.V3")
        self.monitor: AudioAutoMuteMonitor | None = None
        self.dashboard = None
        self.tray = None
        self.hotkeys = None
        self.settings_window = None
        self.shutdown_event = threading.Event()

        # State
        self._muted = False
        self._dashboard_visible = True

    def run(self) -> int:
        """Run the v3 GUI application."""
        if not _try_import_gui_v3():
            self.logger.error(_("GUI dependencies not available. Install with: pip install -e .[v3]"))
            return 1

        # Import GUI modules
        from .v3.dashboard_v3 import DashboardWindowV3
        from .v3.hotkeys_v3 import HotkeyManagerV3
        from .v3.tray_v3 import TrayIconV3, TrayStateV3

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
        self.dashboard = DashboardWindowV3(
            monitor=self.monitor,
            on_close=self._on_dashboard_close,
            on_minimize=self._on_dashboard_minimize,
            on_mute_toggle=self._on_mute_toggle,
            on_show_settings=self._show_settings,
            on_show_battery=self._show_battery_toast,
        )

        # Create tray icon
        self.tray = TrayIconV3(
            on_show_dashboard=self._show_dashboard,
            on_hide_dashboard=self._hide_dashboard,
            on_toggle_mute=self._on_mute_toggle,
            on_open_settings=self._show_settings,
            on_toggle_autostart=self._on_autostart_toggle,
            on_exit=self._on_exit,
            on_show_battery=self._show_battery_toast,
        )

        # Create hotkey manager
        self.hotkeys = HotkeyManagerV3()
        self._register_default_hotkeys()

        # Initial state sync
        earphone_active = self.monitor.was_earphone_active_or_default
        self.dashboard.set_earphone_connected(earphone_active)
        self.tray.set_earphone_connected(earphone_active)

        if self._muted:
            self.dashboard.set_muted(True)
            self.tray.set_state(TrayStateV3.MUTED)

        # Show dashboard at startup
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
                self.logger.info(_("Windows console event received (code=%d). Initiating clean shutdown..."), ctrl_type)
                self.shutdown_event.set()
                return True
            _console_ctrl_handler = HandlerRoutine(win_console_ctrl_handler)
            ctypes.windll.kernel32.SetConsoleCtrlHandler(_console_ctrl_handler, True)
        except Exception as e:
            self.logger.debug("Console handler note: %s", e)

        self.logger.info(_("Audio Auto-Mute Guardian v3 GUI started"))

        # Run CustomTkinter main loop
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
                from .v3.tray_v3 import TrayStateV3
                self.tray.set_state(TrayStateV3.MUTED)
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
            from .v3.settings_v3 import SettingsWindowV3
            self.settings_window = SettingsWindowV3(
                parent=self.dashboard._window if self.dashboard else None,
                on_close=self._on_settings_close,
                on_autostart_change=self._on_autostart_change,
            )
        else:
            self.settings_window.show()

    def _on_settings_close(self) -> None:
        """Handle settings window close."""
        self.settings_window = None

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
                _("Earphone Battery"),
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
        self.logger.info(_("Interrupt signal received (%s). Initiating clean shutdown..."), signum)
        self.shutdown_event.set()
        if self.dashboard and self.dashboard._window:
            self.dashboard._window.quit()

    def _cleanup(self) -> None:
        """Clean up resources."""
        self.logger.info(_("Cleaning up resources..."))

        if self.hotkeys:
            self.hotkeys.stop()

        if self.tray:
            self.tray.stop()

        if self.dashboard:
            self.dashboard.destroy()

        if self.monitor:
            self.monitor.unregister_callbacks()

        comtypes.CoUninitialize()

        self.logger.info(_("Audio monitor stopped. Process exiting."))


def run_cli_mode(args) -> int:
    """Run in CLI mode (original console behavior, uses v2 core)."""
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
        logger.info(_("Interrupt signal received (%s). Initiating clean shutdown..."), signum)
        shutdown_event.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        import ctypes
        from ctypes import wintypes
        HandlerRoutine = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
        def win_console_ctrl_handler(ctrl_type):
            logger.info(_("Windows console event received (code=%d). Initiating clean shutdown..."), ctrl_type)
            shutdown_event.set()
            return True
        _console_ctrl_handler = HandlerRoutine(win_console_ctrl_handler)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(_console_ctrl_handler, True)
    except Exception as e:
        logger.debug("Console handler note: %s", e)

    logger.info(_("Audio Auto-Mute Guardian is running. Waiting for events..."))

    try:
        while not shutdown_event.is_set():
            if shutdown_event.wait(timeout=POLL_INTERVAL):
                break
            monitor.heartbeat_check()
    except (KeyboardInterrupt, SystemExit):
        logger.info(_("KeyboardInterrupt detected."))
    finally:
        print("\n" + _("Stopping audio monitor..."))
        print(_("Cleaning up resources..."))
        monitor.unregister_callbacks()
        comtypes.CoUninitialize()
        print(_("Audio monitor stopped cleanly."))
        logger.info(_("Audio monitor stopped. Process exiting."))

    return 0


def run_service_mode(args) -> int:
    """Run as Windows background service."""
    logger = setup_logger(LOG_LEVEL, LOG_FILE)
    logger.info(_("Starting Audio Auto-Mute Guardian service..."))

    # Initialize COM
    comtypes.CoInitializeEx(COINIT_MULTITHREADED)

    monitor = AudioAutoMuteMonitor(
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
        logger=logger,
    )

    monitor.initialize_state()
    monitor.register_callbacks()

    shutdown_event = threading.Event()

    def signal_handler(signum, frame):
        logger.info(_("Service stop signal received. Initiating clean shutdown..."))
        shutdown_event.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    logger.info(_("Audio Auto-Mute Guardian service running."))

    try:
        while not shutdown_event.is_set():
            if shutdown_event.wait(timeout=POLL_INTERVAL):
                break
            monitor.heartbeat_check()
    except (KeyboardInterrupt, SystemExit):
        logger.info(_("Service interrupted."))
    finally:
        logger.info(_("Stopping service..."))
        monitor.unregister_callbacks()
        comtypes.CoUninitialize()
        logger.info(_("Service stopped cleanly."))

    return 0


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description=_("Windows Audio Auto-Mute Guardian v3: Mutes speakers when wireless earphones disconnect."),
    )

    # Mode selection
    parser.add_argument(
        "--gui",
        action="store_true",
        help=_("Run with modern CustomTkinter system tray and dashboard GUI (default when installed)")
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help=_("Run in console/CLI mode (legacy)")
    )
    parser.add_argument(
        "--service",
        action="store_true",
        help=_("Run as Windows background service")
    )
    parser.add_argument(
        "--no-tray",
        action="store_true",
        help=_("Run dashboard without system tray")
    )

    # Language selection
    languages = get_available_languages()
    lang_choices = list(languages.keys())
    parser.add_argument(
        "--language", "--lang",
        type=str,
        choices=lang_choices,
        default=None,
        help=_("Set UI language (default: auto-detect)")
    )

    # Existing CLI arguments
    parser.add_argument("--list-devices", action="store_true", help=_("List audio endpoints, then exit"))
    parser.add_argument("--test-mute", action="store_true", help=_("Test mute on default device, then exit"))
    parser.add_argument("--device", type=str, default=None, help=_("Override earphone device name"))
    parser.add_argument("--device-id", type=str, default=None, help=_("Override earphone device ID"))
    parser.add_argument("--restore", action="store_true", help=_("Enable restore on reconnect"))
    parser.add_argument("--pause-media", action="store_true", help=_("Send media pause on disconnect"))
    parser.add_argument("--notify", action="store_true", help=_("Enable desktop notifications"))
    parser.add_argument("--no-notify", action="store_true", help=_("Disable desktop notifications"))
    parser.add_argument("--safe-volume", type=int, default=None, help=_("Safe volume cap percentage"))
    parser.add_argument("--mute-all", action="store_true", help=_("Mute all outputs on disconnect"))
    parser.add_argument("--battery", action="store_true", help=_("Query battery, then exit"))
    parser.add_argument("--no-battery", action="store_true", help=_("Disable battery monitoring"))
    parser.add_argument("--battery-interval", type=float, default=None, help=_("Battery check interval"))
    parser.add_argument("--log-level", type=str, default=None, choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    parser.add_argument("--debug", action="store_true", help=_("Shortcut for --log-level DEBUG"))
    parser.add_argument("--log-file", type=str, default=None, help=_("Log file path"))

    args = parser.parse_args()

    # Setup i18n early
    setup_i18n(args.language)

    # Determine mode
    cli_args = any([
        args.list_devices, args.test_mute, args.battery,
        args.device, args.device_id, args.restore, args.pause_media,
        args.notify, args.no_notify, args.safe_volume, args.mute_all,
        args.no_battery, args.battery_interval, args.log_level, args.debug, args.log_file
    ])

    if args.service:
        return run_service_mode(args)
    elif args.cli or (cli_args and not args.gui):
        return run_cli_mode(args)
    else:
        # GUI mode (v3)
        if not _try_import_gui_v3():
            print(_("GUI dependencies not installed. Run: pip install -e .[v3]"))
            print(_("Falling back to CLI mode..."))
            return run_cli_mode(args)

        app = GUIApplicationV3(args)
        return app.run()


if __name__ == "__main__":
    sys.exit(main())
