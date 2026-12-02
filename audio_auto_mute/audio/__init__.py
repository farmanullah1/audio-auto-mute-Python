"""
Audio device handling package for Audio Auto-Mute Guardian.
"""
from .devices import (
    get_friendly_name,
    get_device_state,
    is_device_active,
    get_default_render_device,
)
from .mute import mute_endpoint, restore_endpoint
from .callbacks import AudioAutoMuteMonitor

__all__ = [
    "get_friendly_name",
    "get_device_state",
    "is_device_active",
    "get_default_render_device",
    "mute_endpoint",
    "restore_endpoint",
    "AudioAutoMuteMonitor",
]