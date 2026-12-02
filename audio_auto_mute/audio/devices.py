"""
Audio device enumeration and state queries for Audio Auto-Mute Guardian.
"""
import comtypes
from typing import Optional, Tuple

from pycaw.pycaw import AudioUtilities, IMMDeviceEnumerator


def get_friendly_name(enumerator: IMMDeviceEnumerator, device_id: str) -> str:
    """Safely retrieves the human-readable friendly name of an audio endpoint."""
    if not device_id:
        return "Unknown Device"
    try:
        imm = enumerator.GetDevice(device_id)
        if not imm:
            return "Unknown Device"
        dev = AudioUtilities.CreateDevice(imm)
        return dev.FriendlyName or "Unknown Device"
    except (comtypes.COMError, OSError):
        return "Disconnected Device"


def get_device_state(enumerator: IMMDeviceEnumerator, device_id: str) -> Optional[int]:
    """
    Returns the Windows Core Audio state DWORD:
    1 = DEVICE_STATE_ACTIVE
    2 = DEVICE_STATE_DISABLED
    4 = DEVICE_STATE_NOTPRESENT
    8 = DEVICE_STATE_UNPLUGGED
    Returns None if device cannot be queried.
    """
    if not device_id:
        return None
    try:
        imm = enumerator.GetDevice(device_id)
        if not imm:
            return None
        return imm.GetState()
    except (comtypes.COMError, OSError):
        return None


def is_device_active(enumerator: IMMDeviceEnumerator, device_id: str) -> bool:
    """Returns True if the device exists and is currently in the ACTIVE state."""
    state = get_device_state(enumerator, device_id)
    return state == 1


def get_default_render_device(enumerator: IMMDeviceEnumerator) -> Tuple[Optional[str], Optional[str]]:
    """
    Queries Windows for the current default playback (eRender) console endpoint.
    Returns (device_id, friendly_name) or (None, None).
    """
    try:
        def_imm = enumerator.GetDefaultAudioEndpoint(0, 0)  # flow=0 (eRender), role=0 (eConsole)
        if not def_imm:
            return None, None
        dev_id = def_imm.GetId()
        dev = AudioUtilities.CreateDevice(def_imm)
        return dev_id, (dev.FriendlyName or "Default Playback Device")
    except (comtypes.COMError, OSError):
        return None, None