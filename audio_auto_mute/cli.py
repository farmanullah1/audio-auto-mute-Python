"""
Command-line interface for Audio Auto-Mute Guardian.
"""
import argparse
import comtypes
import signal
import sys
import threading

from .config import (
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


def main():
    parser = argparse.ArgumentParser(
        description="Windows Audio Auto-Mute Guardian: Mutes speakers when wireless earphones disconnect."
    )
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="List all audio playback endpoints with their names, states, and IDs, then exit."
    )
    parser.add_argument(
        "--test-mute",
        action="store_true",
        help="Test volume mute control on the default playback device (mutes for 2s, restores, then exits)."
    )
    parser.add_argument(
        "--device",
        type=str,
        default=None,
        help="Override EARPHONE_DEVICE_NAME directly from the command line (e.g. --device 'RONiN ECLIPSE')."
    )
    parser.add_argument(
        "--device-id",
        type=str,
        default=None,
        help="Override EARPHONE_DEVICE_ID directly from the command line."
    )
    parser.add_argument(
        "--restore",
        action="store_true",
        help="Enable RESTORE_ON_EARPHONE_RECONNECT behavior via command line."
    )
    parser.add_argument(
        "--pause-media",
        action="store_true",
        help="Send a Windows Media Play/Pause key event on disconnect to pause background playback."
    )
    parser.add_argument(
        "--notify",
        action="store_true",
        help="Enable native Windows desktop notifications when earphones disconnect."
    )
    parser.add_argument(
        "--no-notify",
        action="store_true",
        help="Disable native Windows desktop notifications on disconnect."
    )
    parser.add_argument(
        "--safe-volume",
        type=int,
        default=None,
        help="Cap speaker volume slider to this percentage (0-100) when muting to prevent loud bursts if accidentally unmuted."
    )
    parser.add_argument(
        "--mute-all",
        action="store_true",
        help="Enable broad protection mode: mute ALL active playback endpoints on disconnect."
    )
    parser.add_argument(
        "--battery",
        action="store_true",
        help="Query and display connected wireless earphone battery percentage, then exit."
    )
    parser.add_argument(
        "--no-battery",
        action="store_true",
        help="Disable background earphone battery monitoring."
    )
    parser.add_argument(
        "--battery-interval",
        type=float,
        default=None,
        help="Override BATTERY_CHECK_INTERVAL in seconds (default: 30.0)."
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default=None,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Set logging verbosity level (default: INFO)."
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Shortcut for --log-level DEBUG."
    )
    parser.add_argument(
        "--log-file",
        type=str,
        default=None,
        help="Optional path to write log output."
    )
    args = parser.parse_args()

    if args.list_devices:
        print_devices_summary()
        return 0

    if args.test_mute:
        return run_test_mute()

    # CLI overrides for runtime convenience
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

    if args.battery:
        logger = setup_logger("ERROR", None)
        info = query_bluetooth_battery(target_names=effective_name, logger=logger)
        print_battery_summary(info, str(effective_name) if effective_name else None)
        return 0

    # Initialize COM in MTA mode for background callback support
    comtypes.CoInitializeEx(COINIT_MULTITHREADED)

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

    # Print comprehensive status dashboard matching Section 19 layout
    print("\n" + monitor.format_status_display() + "\n")

    shutdown_event = threading.Event()

    def signal_handler(signum, frame):
        logger.info("Interrupt signal received (%s). Initiating clean shutdown...", signum)
        shutdown_event.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Register Win32 console handler for clean exit when terminal window [X] is clicked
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


if __name__ == "__main__":
    sys.exit(main())