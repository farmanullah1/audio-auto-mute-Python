"""
Battery monitoring package for Audio Auto-Mute Guardian.
"""
from .monitor import EarphoneBatteryInfo, print_battery_summary
from .query import query_bluetooth_battery

__all__ = ["EarphoneBatteryInfo", "print_battery_summary", "query_bluetooth_battery"]