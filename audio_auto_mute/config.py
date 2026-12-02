"""
Configuration constants and type definitions for Audio Auto-Mute Guardian.
Extended with Windows Registry-backed settings for GUI persistence.
"""
import json
import logging
import sys
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Union, Any, Dict

try:
    import winreg
    HAS_WINREG = True
except ImportError:
    HAS_WINREG = False

logger = logging.getLogger(__name__)

# Type aliases for clarity
EarphoneTarget = Optional[Union[str, List[str]]]
DeviceId = Optional[str]

# ==============================================================================
# DEFAULT VALUES (used when no registry/JSON config exists)
# ==============================================================================

DEFAULT_EARPHONE_DEVICE_NAME: EarphoneTarget = "RONiN ECLIPSE"
DEFAULT_EARPHONE_DEVICE_ID: DeviceId = "{0.0.0.00000000}.{73504252-5a55-4e32-8eb1-1a96cc0659e2}"
DEFAULT_MUTE_NEW_DEFAULT_ONLY: bool = True
DEFAULT_MUTE_ALL_NON_EARPHONE_OUTPUTS: bool = False
DEFAULT_RESTORE_ON_EARPHONE_RECONNECT: bool = False
DEFAULT_PAUSE_MEDIA_ON_DISCONNECT: bool = False
DEFAULT_NOTIFY_ON_DISCONNECT: bool = True
DEFAULT_SAFE_VOLUME_CAP: Optional[int] = None
DEFAULT_POLL_INTERVAL: float = 1.0
DEFAULT_BATTERY_MONITORING_ENABLED: bool = True
DEFAULT_BATTERY_CHECK_INTERVAL: float = 30.0
DEFAULT_LOW_BATTERY_WARNING_ENABLED: bool = True
DEFAULT_LOW_BATTERY_THRESHOLD: int = 20
DEFAULT_LOG_LEVEL: str = "INFO"
DEFAULT_LOG_FILE: Optional[str] = None
DEFAULT_AUTO_START: bool = False
DEFAULT_THEME_MODE: str = "auto"
DEFAULT_HOTKEYS: Dict[str, str] = {
    "mute": "win+alt+m",
    "unmute": "win+alt+u",
    "show_dashboard": "win+alt+s",
    "battery_toast": "win+alt+b",
}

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

# Registry paths
REG_KEY_PATH = r"Software\AudioAutoMute"
REG_VALUES_KEY = "Settings"


@dataclass(slots=True)
class SavedDeviceState:
    """Stores previous state of a device that was muted by the script."""
    name: str
    previous_mute: bool
    previous_vol: float
    script_muted: bool = False
    volume_reduced: bool = False


class SettingsManager:
    """
    Manages application settings with Windows Registry persistence (HKCU).
    Falls back to JSON file if registry unavailable.
    """
    _instance: Optional["SettingsManager"] = None

    def __new__(cls) -> "SettingsManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        self._settings: Dict[str, Any] = {}
        self._listeners: list = []
        self._load_settings()

    def _load_settings(self) -> None:
        """Load settings from registry, then JSON fallback, then defaults."""
        self._settings = self._get_defaults()

        if HAS_WINREG and sys.platform == "win32":
            try:
                self._load_from_registry()
                logger.debug("Loaded settings from Windows Registry")
                return
            except Exception as e:
                logger.debug("Registry load failed, trying JSON: %s", e)

        try:
            self._load_from_json()
            logger.debug("Loaded settings from JSON file")
        except Exception as e:
            logger.debug("JSON load failed, using defaults: %s", e)

    def _get_defaults(self) -> Dict[str, Any]:
        return {
            "earphone_device_name": DEFAULT_EARPHONE_DEVICE_NAME,
            "earphone_device_id": DEFAULT_EARPHONE_DEVICE_ID,
            "mute_new_default_only": DEFAULT_MUTE_NEW_DEFAULT_ONLY,
            "mute_all_non_earphone_outputs": DEFAULT_MUTE_ALL_NON_EARPHONE_OUTPUTS,
            "restore_on_earphone_reconnect": DEFAULT_RESTORE_ON_EARPHONE_RECONNECT,
            "pause_media_on_disconnect": DEFAULT_PAUSE_MEDIA_ON_DISCONNECT,
            "notify_on_disconnect": DEFAULT_NOTIFY_ON_DISCONNECT,
            "safe_volume_cap": DEFAULT_SAFE_VOLUME_CAP,
            "poll_interval": DEFAULT_POLL_INTERVAL,
            "battery_monitoring_enabled": DEFAULT_BATTERY_MONITORING_ENABLED,
            "battery_check_interval": DEFAULT_BATTERY_CHECK_INTERVAL,
            "low_battery_warning_enabled": DEFAULT_LOW_BATTERY_WARNING_ENABLED,
            "low_battery_threshold": DEFAULT_LOW_BATTERY_THRESHOLD,
            "log_level": DEFAULT_LOG_LEVEL,
            "log_file": DEFAULT_LOG_FILE,
            "auto_start": DEFAULT_AUTO_START,
            "theme_mode": DEFAULT_THEME_MODE,
            "hotkeys": DEFAULT_HOTKEYS.copy(),
        }

    def _load_from_registry(self) -> None:
        """Load settings from HKCU\\Software\\AudioAutoMute\\Settings."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY_PATH) as key:
                value, _ = winreg.QueryValueEx(key, REG_VALUES_KEY)
                if value:
                    reg_settings = json.loads(value)
                    self._settings.update(reg_settings)
        except FileNotFoundError:
            pass
        except Exception as e:
            logger.warning("Failed to parse registry settings: %s", e)

    def _load_from_json(self) -> None:
        """Load settings from config.json in user data directory."""
        import os
        config_dir = os.path.join(os.environ.get("APPDATA", ""), "AudioAutoMute")
        config_file = os.path.join(config_dir, "config.json")
        if os.path.exists(config_file):
            with open(config_file, "r", encoding="utf-8") as f:
                json_settings = json.load(f)
                self._settings.update(json_settings)

    def save(self) -> bool:
        """Save current settings to registry (and JSON as backup)."""
        success = False
        if HAS_WINREG and sys.platform == "win32":
            try:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY_PATH) as key:
                    winreg.SetValueEx(key, REG_VALUES_KEY, 0, winreg.REG_SZ, json.dumps(self._settings))
                success = True
                logger.debug("Settings saved to Windows Registry")
            except Exception as e:
                logger.warning("Failed to save to registry: %s", e)

        # Also save to JSON as backup
        try:
            import os
            config_dir = os.path.join(os.environ.get("APPDATA", ""), "AudioAutoMute")
            os.makedirs(config_dir, exist_ok=True)
            config_file = os.path.join(config_dir, "config.json")
            with open(config_file, "w", encoding="utf-8") as f:
                json.dump(self._settings, f, indent=2)
            if not success:
                success = True
            logger.debug("Settings saved to JSON file")
        except Exception as e:
            logger.warning("Failed to save to JSON: %s", e)

        return success

    def get(self, key: str, default: Any = None) -> Any:
        return self._settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        old_value = self._settings.get(key)
        if old_value != value:
            self._settings[key] = value
            self._notify_listeners(key, value)

    def update(self, settings: Dict[str, Any]) -> None:
        changed = {}
        for key, value in settings.items():
            if self._settings.get(key) != value:
                self._settings[key] = value
                changed[key] = value
        if changed:
            self._notify_listeners(changed)

    def _notify_listeners(self, *args) -> None:
        for callback in self._listeners:
            try:
                callback(*args)
            except Exception as e:
                logger.debug("Settings listener error: %s", e)

    def add_listener(self, callback) -> None:
        self._listeners.append(callback)

    def remove_listener(self, callback) -> None:
        if callback in self._listeners:
            self._listeners.remove(callback)

    def all(self) -> Dict[str, Any]:
        return self._settings.copy()

    def reset_to_defaults(self) -> None:
        self._settings = self._get_defaults()
        self._notify_listeners("reset", self._settings)


_settings_manager: Optional[SettingsManager] = None


def get_settings_manager() -> SettingsManager:
    global _settings_manager
    if _settings_manager is None:
        _settings_manager = SettingsManager()
    return _settings_manager


# ==============================================================================
# BACKWARD COMPATIBILITY: Module-level constants that read from SettingsManager
# These allow existing code to work unchanged while using registry-backed settings
# ==============================================================================

def _get_setting(key: str, default: Any) -> Any:
    return get_settings_manager().get(key, default)


# User-facing configuration (backward compatible)
EARPHONE_DEVICE_NAME: EarphoneTarget = _get_setting("earphone_device_name", DEFAULT_EARPHONE_DEVICE_NAME)
EARPHONE_DEVICE_ID: DeviceId = _get_setting("earphone_device_id", DEFAULT_EARPHONE_DEVICE_ID)
MUTE_NEW_DEFAULT_ONLY: bool = _get_setting("mute_new_default_only", DEFAULT_MUTE_NEW_DEFAULT_ONLY)
MUTE_ALL_NON_EARPHONE_OUTPUTS: bool = _get_setting("mute_all_non_earphone_outputs", DEFAULT_MUTE_ALL_NON_EARPHONE_OUTPUTS)
RESTORE_ON_EARPHONE_RECONNECT: bool = _get_setting("restore_on_earphone_reconnect", DEFAULT_RESTORE_ON_EARPHONE_RECONNECT)
PAUSE_MEDIA_ON_DISCONNECT: bool = _get_setting("pause_media_on_disconnect", DEFAULT_PAUSE_MEDIA_ON_DISCONNECT)
NOTIFY_ON_DISCONNECT: bool = _get_setting("notify_on_disconnect", DEFAULT_NOTIFY_ON_DISCONNECT)
SAFE_VOLUME_CAP: Optional[int] = _get_setting("safe_volume_cap", DEFAULT_SAFE_VOLUME_CAP)
POLL_INTERVAL: float = _get_setting("poll_interval", DEFAULT_POLL_INTERVAL)
BATTERY_MONITORING_ENABLED: bool = _get_setting("battery_monitoring_enabled", DEFAULT_BATTERY_MONITORING_ENABLED)
BATTERY_CHECK_INTERVAL: float = _get_setting("battery_check_interval", DEFAULT_BATTERY_CHECK_INTERVAL)
LOW_BATTERY_WARNING_ENABLED: bool = _get_setting("low_battery_warning_enabled", DEFAULT_LOW_BATTERY_WARNING_ENABLED)
LOW_BATTERY_THRESHOLD: int = _get_setting("low_battery_threshold", DEFAULT_LOW_BATTERY_THRESHOLD)
LOG_LEVEL: str = _get_setting("log_level", DEFAULT_LOG_LEVEL)
LOG_FILE: Optional[str] = _get_setting("log_file", DEFAULT_LOG_FILE)
AUTO_START: bool = _get_setting("auto_start", DEFAULT_AUTO_START)
THEME_MODE: str = _get_setting("theme_mode", DEFAULT_THEME_MODE)
HOTKEYS: Dict[str, str] = _get_setting("hotkeys", DEFAULT_HOTKEYS.copy())


def refresh_config() -> None:
    """Refresh module-level constants from SettingsManager (call after settings change)."""
    global EARPHONE_DEVICE_NAME, EARPHONE_DEVICE_ID, MUTE_NEW_DEFAULT_ONLY
    global MUTE_ALL_NON_EARPHONE_OUTPUTS, RESTORE_ON_EARPHONE_RECONNECT
    global PAUSE_MEDIA_ON_DISCONNECT, NOTIFY_ON_DISCONNECT, SAFE_VOLUME_CAP
    global POLL_INTERVAL, BATTERY_MONITORING_ENABLED, BATTERY_CHECK_INTERVAL
    global LOW_BATTERY_WARNING_ENABLED, LOW_BATTERY_THRESHOLD, LOG_LEVEL
    global LOG_FILE, AUTO_START, THEME_MODE, HOTKEYS

    mgr = get_settings_manager()
    EARPHONE_DEVICE_NAME = mgr.get("earphone_device_name", DEFAULT_EARPHONE_DEVICE_NAME)
    EARPHONE_DEVICE_ID = mgr.get("earphone_device_id", DEFAULT_EARPHONE_DEVICE_ID)
    MUTE_NEW_DEFAULT_ONLY = mgr.get("mute_new_default_only", DEFAULT_MUTE_NEW_DEFAULT_ONLY)
    MUTE_ALL_NON_EARPHONE_OUTPUTS = mgr.get("mute_all_non_earphone_outputs", DEFAULT_MUTE_ALL_NON_EARPHONE_OUTPUTS)
    RESTORE_ON_EARPHONE_RECONNECT = mgr.get("restore_on_earphone_reconnect", DEFAULT_RESTORE_ON_EARPHONE_RECONNECT)
    PAUSE_MEDIA_ON_DISCONNECT = mgr.get("pause_media_on_disconnect", DEFAULT_PAUSE_MEDIA_ON_DISCONNECT)
    NOTIFY_ON_DISCONNECT = mgr.get("notify_on_disconnect", DEFAULT_NOTIFY_ON_DISCONNECT)
    SAFE_VOLUME_CAP = mgr.get("safe_volume_cap", DEFAULT_SAFE_VOLUME_CAP)
    POLL_INTERVAL = mgr.get("poll_interval", DEFAULT_POLL_INTERVAL)
    BATTERY_MONITORING_ENABLED = mgr.get("battery_monitoring_enabled", DEFAULT_BATTERY_MONITORING_ENABLED)
    BATTERY_CHECK_INTERVAL = mgr.get("battery_check_interval", DEFAULT_BATTERY_CHECK_INTERVAL)
    LOW_BATTERY_WARNING_ENABLED = mgr.get("low_battery_warning_enabled", DEFAULT_LOW_BATTERY_WARNING_ENABLED)
    LOW_BATTERY_THRESHOLD = mgr.get("low_battery_threshold", DEFAULT_LOW_BATTERY_THRESHOLD)
    LOG_LEVEL = mgr.get("log_level", DEFAULT_LOG_LEVEL)
    LOG_FILE = mgr.get("log_file", DEFAULT_LOG_FILE)
    AUTO_START = mgr.get("auto_start", DEFAULT_AUTO_START)
    THEME_MODE = mgr.get("theme_mode", DEFAULT_THEME_MODE)
    HOTKEYS = mgr.get("hotkeys", DEFAULT_HOTKEYS.copy())

    # Notify theme manager
    from .gui.theme import get_theme_manager
    theme_mode = ThemeMode(THEME_MODE) if THEME_MODE in ("auto", "light", "dark") else ThemeMode.AUTO
    get_theme_manager().set_mode(theme_mode)


from enum import Enum


class ThemeMode(Enum):
    LIGHT = "light"
    DARK = "dark"
    AUTO = "auto"