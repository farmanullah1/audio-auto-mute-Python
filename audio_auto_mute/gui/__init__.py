"""
GUI package for Audio Auto-Mute Guardian.
"""
from .theme import ThemeManager, get_theme_manager
from .tray import TrayIcon, TrayState
from .dashboard import DashboardWindow
from .settings import SettingsWindow
from .charts import BatteryChart
from .hotkeys import HotkeyManager

__all__ = [
    "ThemeManager",
    "get_theme_manager",
    "TrayIcon",
    "TrayState",
    "DashboardWindow",
    "SettingsWindow",
    "BatteryChart",
    "HotkeyManager",
]