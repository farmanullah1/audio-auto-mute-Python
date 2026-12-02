"""
Audio Auto-Mute Guardian - Main package.
"""
from .config import (
    EARPHONE_DEVICE_NAME,
    EARPHONE_DEVICE_ID,
    MUTE_NEW_DEFAULT_ONLY,
    MUTE_ALL_NON_EARPHONE_OUTPUTS,
    RESTORE_ON_EARPHONE_RECONNECT,
    PAUSE_MEDIA_ON_DISCONNECT,
    NOTIFY_ON_DISCONNECT,
    SAFE_VOLUME_CAP,
    POLL_INTERVAL,
    BATTERY_MONITORING_ENABLED,
    BATTERY_CHECK_INTERVAL,
    LOW_BATTERY_WARNING_ENABLED,
    LOW_BATTERY_THRESHOLD,
    LOG_LEVEL,
    LOG_FILE,
    EARPHONE_KEYWORDS,
    COINIT_MULTITHREADED,
    SavedDeviceState,
)
from .logger import setup_logger
from .audio import AudioAutoMuteMonitor
from .battery import EarphoneBatteryInfo, print_battery_summary, query_bluetooth_battery
from .notifications import trigger_media_pause, show_desktop_notification
from .audio.devices import (
    get_friendly_name,
    get_device_state,
    is_device_active,
    get_default_render_device,
)
from .audio.mute import mute_endpoint, restore_endpoint

__all__ = [
    # Config
    "EARPHONE_DEVICE_NAME",
    "EARPHONE_DEVICE_ID",
    "MUTE_NEW_DEFAULT_ONLY",
    "MUTE_ALL_NON_EARPHONE_OUTPUTS",
    "RESTORE_ON_EARPHONE_RECONNECT",
    "PAUSE_MEDIA_ON_DISCONNECT",
    "NOTIFY_ON_DISCONNECT",
    "SAFE_VOLUME_CAP",
    "POLL_INTERVAL",
    "BATTERY_MONITORING_ENABLED",
    "BATTERY_CHECK_INTERVAL",
    "LOW_BATTERY_WARNING_ENABLED",
    "LOW_BATTERY_THRESHOLD",
    "LOG_LEVEL",
    "LOG_FILE",
    "EARPHONE_KEYWORDS",
    "COINIT_MULTITHREADED",
    "SavedDeviceState",
    # Logger
    "setup_logger",
    # Core classes
    "AudioAutoMuteMonitor",
    # Battery
    "EarphoneBatteryInfo",
    "print_battery_summary",
    "query_bluetooth_battery",
    # Notifications
    "trigger_media_pause",
    "show_desktop_notification",
    # Audio devices
    "get_friendly_name",
    "get_device_state",
    "is_device_active",
    "get_default_render_device",
    # Audio mute
    "mute_endpoint",
    "restore_endpoint",
]