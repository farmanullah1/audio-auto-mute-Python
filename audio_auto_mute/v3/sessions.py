"""
v3 Audio Session Management - Per-app volume control via WASAPI.
Phase 5 implementation with comtypes/pycaw integration.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import comtypes
from pycaw.pycaw import (
    AudioUtilities,
    IAudioSessionControl2,
    IAudioSessionEnumerator,
    ISimpleAudioVolume,
)

from .i18n import _

logger = logging.getLogger(__name__)


@dataclass
class AudioSession:
    """Represents an audio session (app)."""
    process_id: int
    process_name: str
    display_name: str
    is_system_sound: bool
    volume: float  # 0.0 - 1.0
    muted: bool
    session_instance: Any | None = None  # IAudioSessionControl COM object
    volume_interface: Any | None = None  # ISimpleAudioVolume COM object


class AudioSessionManager:
    """
    Manages per-app audio sessions using WASAPI (IAudioSessionEnumerator).
    Provides fine-grained mute/volume control per application.
    """

    SYSTEM_PROCESSES = {
        "System Sounds",
        "Windows Audio Device Graph Isolation",
        "audiodg.exe",
        "svchost.exe",
        "services.exe",
    }

    def __init__(self) -> None:
        self._sessions: list[AudioSession] = []
        self._excluded_apps = set(self.SYSTEM_PROCESSES)
        self._enumerator: IAudioSessionEnumerator | None = None

    # ── WASAPI session enumeration ──

    def _get_session_enumerator(self) -> IAudioSessionEnumerator | None:
        """Get or create the audio session enumerator."""
        try:
            if self._enumerator is None:
                self._enumerator = AudioUtilities.GetSessionEnumerator()
            return self._enumerator
        except Exception as e:
            logger.debug("Failed to get session enumerator: %s", e)
            return None

    def refresh_sessions(self) -> list[AudioSession]:
        """
        Enumerate all active audio sessions using WASAPI.
        Returns list of AudioSession objects.
        """
        sessions: list[AudioSession] = []
        enumerator = self._get_session_enumerator()

        if enumerator is None:
            logger.debug("No session enumerator available")
            self._sessions = []
            return []

        try:
            count = enumerator.GetCount()
        except Exception as e:
            logger.debug("Failed to get session count: %s", e)
            self._sessions = []
            return []

        for i in range(count):
            try:
                session_control = enumerator.GetSession(i)
                if session_control is None:
                    continue

                # Get session instance and version
                session_instance = session_control.QueryInterface(comtypes.IID_IUnknown)
                try:
                    session_control2 = session_control.QueryInterface(IAudioSessionControl2)
                    process_id = session_control2.GetProcessId()
                    try:
                        display_name = session_control2.GetDisplayName()
                    except Exception:
                        display_name = ""
                except Exception:
                    session_control2 = None
                    process_id = 0
                    display_name = ""

                # Get process name
                process_name = self._get_process_name(process_id) if process_id else ""

                # Skip system processes
                if process_name.lower() in {p.lower() for p in self._excluded_apps}:
                    continue

                # Skip sessions without a process (system sounds)
                if not process_name and not display_name:
                    continue

                # Get volume interface
                volume_interface = None
                volume = 0.0
                muted = False

                try:
                    volume_interface = session_control.QueryInterface(ISimpleAudioVolume)
                    volume = volume_interface.GetMasterVolume()
                    muted = volume_interface.GetMute()
                except Exception as e:
                    logger.debug("Failed to get volume interface for session %d: %s", i, e)

                # Determine if system sound
                is_system_sound = process_name.lower() in {
                    p.lower() for p in self.SYSTEM_PROCESSES
                } or not process_name

                session = AudioSession(
                    process_id=process_id,
                    process_name=process_name,
                    display_name=display_name or process_name or _("Unknown"),
                    is_system_sound=is_system_sound,
                    volume=volume,
                    muted=muted,
                    session_instance=session_instance,
                    volume_interface=volume_interface,
                )
                sessions.append(session)

            except Exception as e:
                logger.debug("Failed to enumerate session %d: %s", i, e)
                continue

        self._sessions = sessions
        logger.debug("Enumerated %d audio sessions", len(sessions))
        return sessions

    def _get_process_name(self, process_id: int) -> str:
        """Get process name from process ID."""
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(0x0400 | 0x0010, False, process_id)  # PROCESS_QUERY_INFORMATION | PROCESS_VM_READ
            if not handle:
                return ""

            try:
                buffer = ctypes.create_unicode_buffer(260)
                size = ctypes.sizeof(buffer)
                if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(ctypes.c_ulong(size))):
                    return buffer.value.split("\\")[-1]
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            pass
        return ""

    # ── Session management ──

    def get_session(self, process_name: str) -> AudioSession | None:
        """Get session by process name."""
        for session in self._sessions:
            if session.process_name.lower() == process_name.lower():
                return session
        return None

    def set_mute(self, process_name: str, muted: bool) -> bool:
        """Mute/unmute a specific app via ISimpleAudioVolume."""
        session = self.get_session(process_name)
        if not session or not session.volume_interface:
            logger.warning("Session or volume interface not found: %s", process_name)
            return False

        try:
            session.volume_interface.SetMute(muted, None)
            session.muted = muted
            logger.info("Set mute %s=%s", process_name, muted)
            return True
        except Exception as e:
            logger.error("Failed to set mute for %s: %s", process_name, e)
            return False

    def set_volume(self, process_name: str, volume: float) -> bool:
        """Set volume for a specific app (0.0 - 1.0)."""
        session = self.get_session(process_name)
        if not session or not session.volume_interface:
            logger.warning("Session or volume interface not found: %s", process_name)
            return False

        try:
            volume = max(0.0, min(1.0, volume))
            session.volume_interface.SetMasterVolume(volume, None)
            session.volume = volume
            logger.info("Set volume %s=%.2f", process_name, volume)
            return True
        except Exception as e:
            logger.error("Failed to set volume for %s: %s", process_name, e)
            return False

    def get_all_sessions(self) -> list[AudioSession]:
        """Get all current sessions (refreshes first)."""
        self.refresh_sessions()
        return self._sessions

    def mute_all_except(self, process_names: list[str]) -> int:
        """Mute all sessions except those in the list. Returns count muted."""
        count = 0
        for session in self._sessions:
            if (
                session.process_name not in process_names
                and session.process_name not in self._excluded_apps
                and not session.muted
            ):
                if self.set_mute(session.process_name, True):
                    count += 1
        return count

    def unmute_all(self) -> int:
        """Unmute all sessions. Returns count unmuted."""
        count = 0
        for session in self._sessions:
            if session.muted:
                if self.set_mute(session.process_name, False):
                    count += 1
        return count

    def add_excluded_app(self, process_name: str) -> None:
        """Add app to exclusion list (never muted)."""
        self._excluded_apps.add(process_name)

    def remove_excluded_app(self, process_name: str) -> None:
        """Remove app from exclusion list."""
        self._excluded_apps.discard(process_name)

    def get_excluded_apps(self) -> list[str]:
        """Get list of excluded apps."""
        return list(self._excluded_apps)

    def get_muted_sessions(self) -> list[AudioSession]:
        """Get list of currently muted sessions."""
        return [s for s in self._sessions if s.muted]

    def get_active_sessions(self) -> list[AudioSession]:
        """Get sessions with non-zero volume."""
        return [s for s in self._sessions if s.volume > 0 and not s.muted]


# Global instance
_session_manager: AudioSessionManager | None = None


def get_session_manager() -> AudioSessionManager:
    """Get global AudioSessionManager instance."""
    global _session_manager
    if _session_manager is None:
        _session_manager = AudioSessionManager()
    return _session_manager
