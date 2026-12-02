"""
Battery monitoring data structures for Audio Auto-Mute Guardian.
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class EarphoneBatteryInfo:
    """
    Structured representation of wireless earphone battery metrics.
    Strictly reports ONLY values actually exposed by Windows/hardware.
    Never guesses, estimates, or synthesizes missing values.
    """
    overall: Optional[int] = None
    left: Optional[int] = None
    right: Optional[int] = None
    case: Optional[int] = None
    charging_overall: Optional[bool] = None
    charging_left: Optional[bool] = None
    charging_right: Optional[bool] = None
    charging_case: Optional[bool] = None
    is_live: bool = True
    last_updated: Optional[float] = None
    device_name: str = "Unknown"

    def format_percentage(self, val: Optional[int]) -> str:
        """Formats battery percentage, explicitly labeling stale values when disconnected."""
        if val is None:
            return "Not available"
        if not self.is_live:
            return f"Last known: {val}%"
        return f"{val}%"

    def format_charging(self, val: Optional[bool]) -> str:
        """Formats charging status."""
        if val is True:
            return "Yes"
        elif val is False:
            return "No"
        return "N/A"

    def summary_str(self) -> str:
        """Single-line summary formatted for logging."""
        parts = []
        if self.left is not None:
            parts.append(f"Left={self.format_percentage(self.left)}")
        if self.right is not None:
            parts.append(f"Right={self.format_percentage(self.right)}")
        if self.case is not None:
            parts.append(f"Case={self.format_percentage(self.case)}")
        if self.overall is not None:
            parts.append(f"Overall={self.format_percentage(self.overall)}")
        if not parts:
            return "Not available"
        status_tag = "" if self.is_live else " (Disconnected)"
        return ", ".join(parts) + status_tag


def print_battery_summary(info: EarphoneBatteryInfo, target_name: Optional[str] = None):
    """Prints a clear, formatted summary of the wireless earphone battery status."""
    print("\n" + "=" * 50)
    print(" Wireless Earphone Status")
    print("=" * 50)
    if target_name:
        print(f"Target:          {target_name}")
    print(f"Device:          {info.device_name}")
    conn_str = "Connected" if info.is_live and (info.overall is not None or info.left is not None) else "Disconnected / Standby"
    print(f"Connection:      {conn_str}\n")
    print(f"Left Earbud:     {info.format_percentage(info.left)}")
    print(f"Right Earbud:    {info.format_percentage(info.right)}")
    print(f"Charging Case:   {info.format_percentage(info.case)}")
    if info.overall is not None or (info.left is None and info.right is None and info.case is None):
        print(f"Overall Battery: {info.format_percentage(info.overall)}")
    print("\nCharging:")
    print(f"Left:            {info.format_charging(info.charging_left)}")
    print(f"Right:           {info.format_charging(info.charging_right)}")
    print(f"Case:            {info.format_charging(info.charging_case)}")
    if info.overall is not None or (info.charging_left is None and info.charging_right is None and info.charging_case is None):
        print(f"Overall:         {info.format_charging(info.charging_overall)}")
    print("=" * 50 + "\n")