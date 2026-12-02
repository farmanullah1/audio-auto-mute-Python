"""
Audio endpoint mute/restore logic for Audio Auto-Mute Guardian.
"""
import comtypes
import logging
import time
from typing import Dict, Optional

from pycaw.pycaw import AudioUtilities, IMMDeviceEnumerator

from ..config import SavedDeviceState


def mute_endpoint(
    enumerator: IMMDeviceEnumerator,
    device_id: str,
    device_name: str,
    saved_states: Dict[str, SavedDeviceState],
    logger: logging.Logger,
    safe_volume_cap: Optional[int] = None,
) -> bool:
    """
    Safely mutes a playback endpoint.
    Remembers previous volume and mute status.
    Optionally caps the master volume slider to safe_volume_cap if specified.
    Guarantees that an already-muted device is never marked as script-muted.
    """
    if not device_id:
        return False

    try:
        imm = enumerator.GetDevice(device_id)
        if not imm:
            logger.warning("Could not acquire device endpoint for ID: %s", device_id)
            return False

        dev = AudioUtilities.CreateDevice(imm)
        vol = dev.EndpointVolume
        if not vol:
            logger.warning("Could not acquire volume interface for: %s", device_name)
            return False

        try:
            current_mute = bool(vol.GetMute())
        except (comtypes.COMError, OSError):
            current_mute = False

        try:
            current_vol = float(vol.GetMasterVolumeLevelScalar())
        except (comtypes.COMError, OSError):
            current_vol = 0.0

        if current_mute:
            logger.info("Device '%s' is already muted. Preserving original mute state.", device_name)
            saved_states[device_id] = SavedDeviceState(
                name=device_name,
                previous_mute=True,
                previous_vol=current_vol,
                script_muted=False,
                volume_reduced=False,
            )
            return True

        # Save previous unmuted state
        saved_states[device_id] = SavedDeviceState(
            name=device_name,
            previous_mute=False,
            previous_vol=current_vol,
            script_muted=True,
            volume_reduced=False,
        )

        # Perform mute
        vol.SetMute(1, None)
        vol_pct = int(round(current_vol * 100))
        logger.warning(
            "*** [ACTION] Muted playback device: '%s' (Volume was: %d%%) ***",
            device_name,
            vol_pct
        )

        # Optional Safe Volume Cap
        if safe_volume_cap is not None:
            safe_scalar = max(0.0, min(1.0, float(safe_volume_cap) / 100.0))
            if current_vol > safe_scalar:
                try:
                    vol.SetMasterVolumeLevelScalar(safe_scalar, None)
                    saved_states[device_id].volume_reduced = True
                    logger.info(
                        "Capped volume slider of '%s' from %d%% to safe level %d%%.",
                        device_name,
                        vol_pct,
                        int(round(safe_scalar * 100))
                    )
                except Exception as vol_err:
                    logger.debug("Could not cap volume scalar: %s", vol_err)

        return True
    except (comtypes.COMError, OSError) as e:
        logger.error("Failed to mute device '%s': %s", device_name, e)
        return False


def restore_endpoint(
    enumerator: IMMDeviceEnumerator,
    device_id: str,
    saved_states: Dict[str, SavedDeviceState],
    logger: logging.Logger
) -> bool:
    """
    Safely restores a previously unmuted device if RESTORE_ON_EARPHONE_RECONNECT is enabled.
    NEVER unmutes a device that was already muted before the script acted.
    """
    state_info = saved_states.get(device_id)
    if not state_info:
        return False

    device_name = state_info.name
    script_muted = state_info.script_muted

    if not script_muted:
        logger.info(
            "Device '%s' was already muted prior to script action; leaving muted.",
            device_name
        )
        return False

    try:
        imm = enumerator.GetDevice(device_id)
        if not imm:
            return False
        dev = AudioUtilities.CreateDevice(imm)
        vol = dev.EndpointVolume
        if not vol:
            return False

        vol.SetMute(0, None)
        state_info.script_muted = False

        # Restore previous volume if it was capped
        if state_info.volume_reduced:
            try:
                vol.SetMasterVolumeLevelScalar(state_info.previous_vol, None)
                state_info.volume_reduced = False
                logger.info(
                    "Restored volume level to %d%% for device '%s'.",
                    int(round(state_info.previous_vol * 100)),
                    device_name
                )
            except Exception as vol_err:
                logger.debug("Could not restore volume scalar: %s", vol_err)

        logger.info("Restored previous unmuted state for device '%s'.", device_name)
        return True
    except (comtypes.COMError, OSError) as e:
        logger.error("Failed to restore mute state for '%s': %s", device_name, e)
        return False


def run_test_mute() -> int:
    """
    Test mute functionality on the default playback device.
    Mutes for 2 seconds, then restores. Returns 0 on success.
    """
    logger = logging.getLogger("AudioAutoMute.TestMute")
    logger.setLevel(logging.INFO)

    try:
        enumerator = AudioUtilities.GetDeviceEnumerator()
    except Exception as e:
        logger.error("Failed to get device enumerator: %s", e)
        return 1

    saved_states: Dict[str, SavedDeviceState] = {}

    try:
        def_imm = enumerator.GetDefaultAudioEndpoint(0, 0)  # flow=0 (eRender), role=0 (eConsole)
        if not def_imm:
            logger.error("No default playback device found")
            return 1

        def_id = def_imm.GetId()
        dev = AudioUtilities.CreateDevice(def_imm)
        name = dev.FriendlyName or "Default Device"
        logger.info("Testing mute on default device: '%s'", name)

        # Mute
        success = mute_endpoint(enumerator, def_id, name, saved_states, logger)
        if not success:
            logger.error("Failed to mute device")
            return 1

        print(f"Muted '{name}'. Waiting 2 seconds...")
        time.sleep(2)

        # Restore
        success = restore_endpoint(enumerator, def_id, saved_states, logger)
        if not success:
            logger.warning("Restore did not apply (device may have been already muted)")
        else:
            print(f"Restored '{name}'.")

        print("Test mute completed successfully.")
        return 0

    except Exception as e:
        logger.error("Test mute failed: %s", e)
        return 1