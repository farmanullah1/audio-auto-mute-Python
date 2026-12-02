"""
Configuration constants and type definitions for Audio Auto-Mute Guardian.
"""
from dataclasses import dataclass
from typing import List, Optional, Union

# Type aliases for clarity
EarphoneTarget = Optional[Union[str, List[str]]]
DeviceId = Optional[str]

# ==============================================================================
# USER CONFIGURATION SECTION
# ==============================================================================

# Exact or partial friendly name of your wireless/Bluetooth earphones.
# Can be a single string (e.g., "RONiN ECLIPSE") or a list of names for multiple headsets.
# Matching is case-insensitive. Set to None for automatic earphone detection.
# Examples: "RONiN ECLIPSE", ["RONiN ECLIPSE", "Sony WH-1000XM4", "AirPods Pro"]
EARPHONE_DEVICE_NAME: EarphoneTarget = "RONiN ECLIPSE"

# Optional: Exact Windows Core Audio Endpoint ID for your earphones.
# If provided, this ID takes precedence over EARPHONE_DEVICE_NAME.
# Run `python audio_auto_mute.py --list-devices` to view all device IDs.
# Example: "{0.0.0.00000000}.{73504252-5a55-4e32-8eb1-1a96cc0659e2}"
EARPHONE_DEVICE_ID: DeviceId = "{0.0.0.00000000}.{73504252-5a55-4e32-8eb1-1a96cc0659e2}"

# When earphones disconnect and Windows switches default output to speakers:
# True  = Mute ONLY the newly selected default playback device (Recommended).
# False = Do not automatically mute the new default device.
MUTE_NEW_DEFAULT_ONLY: bool = True

# Optional broad-protection mode:
# If True, mutes ALL currently active render output endpoints (except earphones)
# when earphones disconnect.
# Default: False (conservative, safe default).
MUTE_ALL_NON_EARPHONE_OUTPUTS: bool = False

# Optional restoration behavior:
# If True, when earphones reconnect and become default again, the script will
# restore the previous mute state of the device it muted.
# IMPORTANT: If the speakers were ALREADY muted before the script acted, they will
# NEVER be unmuted under any circumstances, preserving your manual mute preference.
# Default: False (conservative: leaves device muted until you manually unmute).
RESTORE_ON_EARPHONE_RECONNECT: bool = False

# Optional Media Pause:
# If True, sends a standard Windows Media Key (VK_MEDIA_PLAY_PAUSE) event
# when earphones disconnect to pause background YouTube, Spotify, or media playback.
# Default: False (leaves media players untouched unless requested).
PAUSE_MEDIA_ON_DISCONNECT: bool = False

# Optional Desktop Notification:
# If True, displays a native Windows desktop toast notification when earphones disconnect and speakers are muted.
# Default: True.
NOTIFY_ON_DISCONNECT: bool = True

# Optional Safe Volume Cap:
# If set to an integer percentage (e.g., 15), lowers the speaker volume slider to this percentage
# upon disconnect in addition to muting. Protects against sudden sound bursts if accidentally unmuted.
# Set to None to keep the existing speaker volume level unchanged.
# Default: None.
SAFE_VOLUME_CAP: Optional[int] = None

# Heartbeat interval in seconds. Event-driven callbacks handle transitions in real-time
# (< 20ms); this interval provides a lightweight fail-safe sync and ensures
# instant responsiveness to Ctrl+C interrupt signals.
POLL_INTERVAL: float = 1.0

# ==============================================================================
# BATTERY MONITORING CONFIGURATION
# ==============================================================================

# Enable or disable background battery monitoring for connected earphones.
# Default: True.
BATTERY_MONITORING_ENABLED: bool = True

# Battery status query interval in seconds.
# Default: 30.0 seconds (lightweight, minimal CPU/memory impact).
BATTERY_CHECK_INTERVAL: float = 30.0

# Low battery warning configuration.
# When True, logs a warning if earphone or case battery falls to or below threshold.
LOW_BATTERY_WARNING_ENABLED: bool = True
LOW_BATTERY_THRESHOLD: int = 20  # Percentage (e.g. 20%)

# Logging level: "DEBUG", "INFO", "WARNING", "ERROR"
LOG_LEVEL: str = "INFO"

# Optional path to a log file. If None, logs only to console (stdout).
# If a filename is specified, RotatingFileHandler prevents unlimited file growth (max 1MB).
LOG_FILE: Optional[str] = None

# Common keywords used to identify wireless earphones/headsets when auto-detecting
EARPHONE_KEYWORDS = (
    "headphone",
    "headphones",
    "headset",
    "earphone",
    "earphones",
    "earbuds",
    "airpods",
    "buds",
    "wireless",
    "bluetooth",
    "ronin",
    "wh-",
    "wf-",
)

# COM initialization constants
COINIT_MULTITHREADED = 0


@dataclass(slots=True)
class SavedDeviceState:
    """Stores previous state of a device that was muted by the script."""
    name: str
    previous_mute: bool
    previous_vol: float
    script_muted: bool = False
    volume_reduced: bool = False