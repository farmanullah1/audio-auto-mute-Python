"""
Battery monitoring data structures for Audio Auto-Mute Guardian.
Extended with circular buffer for historical battery data (charts).
"""
import time
import threading
from dataclasses import dataclass, field
from typing import Optional, List, Tuple
from collections import deque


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


@dataclass
class BatteryHistoryPoint:
    """Single battery history data point."""
    timestamp: float
    overall: Optional[int]
    left: Optional[int]
    right: Optional[int]
    case: Optional[int]
    is_live: bool


class BatteryHistoryBuffer:
    """
    Circular buffer for storing battery history data.
    Max 2880 points @ 30s interval = 24 hours of history.
    Thread-safe for concurrent access from monitor and GUI.
    """
    def __init__(self, max_points: int = 2880) -> None:
        self._max_points = max_points
        self._buffer: deque = deque(maxlen=max_points)
        self._lock = threading.RLock()

    def add(self, info: EarphoneBatteryInfo) -> None:
        """Add a battery reading to the buffer."""
        with self._lock:
            point = BatteryHistoryPoint(
                timestamp=info.last_updated or time.time(),
                overall=info.overall,
                left=info.left,
                right=info.right,
                case=info.case,
                is_live=info.is_live,
            )
            self._buffer.append(point)

    def get_all(self) -> List[BatteryHistoryPoint]:
        """Get all history points (thread-safe copy)."""
        with self._lock:
            return list(self._buffer)

    def get_recent(self, seconds: float = 3600) -> List[BatteryHistoryPoint]:
        """Get history points from the last N seconds."""
        with self._lock:
            cutoff = time.time() - seconds
            return [p for p in self._buffer if p.timestamp >= cutoff]

    def clear(self) -> None:
        with self._lock:
            self._buffer.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._buffer)


# Global history buffer instance
_history_buffer: Optional[BatteryHistoryBuffer] = None
_history_lock = threading.Lock()


def get_history_buffer() -> BatteryHistoryBuffer:
    global _history_buffer
    with _history_lock:
        if _history_buffer is None:
            _history_buffer = BatteryHistoryBuffer()
        return _history_buffer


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