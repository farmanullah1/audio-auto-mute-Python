"""
Audio Auto-Mute Guardian v3 - Modern UI Package.
"""
from __future__ import annotations

__version__ = "3.0.0"
__author__ = "Audio Guardian Contributors"

# Re-export core modules for backward compatibility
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
    refresh_config,
)
from ..logger import setup_logger
from .i18n import _, get_available_languages, setup_i18n

__all__ = [
    # Core config
    "get_settings_manager",
    "refresh_config",
    "EARPHONE_DEVICE_NAME",
    "EARPHONE_DEVICE_ID",
    "MUTE_NEW_DEFAULT_ONLY",
    "MUTE_ALL_NON_EARPHONE_OUTPUTS",
    "RESTORE_ON_EARPHONE_RECONNECT",
    "PAUSE_MEDIA_ON_DISCONNECT",
    "NOTIFY_ON_DISCONNECT",
    "SAFE_VOLUME_CAP",
    "BATTERY_MONITORING_ENABLED",
    "BATTERY_CHECK_INTERVAL",
    "LOW_BATTERY_WARNING_ENABLED",
    "LOW_BATTERY_THRESHOLD",
    "LOG_LEVEL",
    "LOG_FILE",
    "POLL_INTERVAL",
    "COINIT_MULTITHREADED",
    # Core modules
    "setup_logger",
    "AudioAutoMuteMonitor",
    "query_bluetooth_battery",
    "print_battery_summary",
    "print_devices_summary",
    "run_test_mute",
    # i18n
    "_",
    "setup_i18n",
    "get_available_languages",
]
