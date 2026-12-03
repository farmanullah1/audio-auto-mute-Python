"""
v3 Per-Device Profiles - Auto-switch settings per earphone.
Phase 3 implementation with device matching, auto-switch, and callbacks.
"""
from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .i18n import _

logger = logging.getLogger(__name__)


@dataclass
class DeviceProfile:
    """Device profile data model."""
    id: str
    name: str
    device_id: str
    device_name_contains: str
    settings: dict[str, Any]
    created: str
    last_used: str
    is_default: bool = False


class ProfileManager:
    """
    Manages per-device profiles with auto-switching on device connect.
    
    Features:
    - Profile persistence to JSON in %APPDATA%
    - Device matching by exact ID or name substring
    - Auto-switch on earphone connect/disconnect
    - Callbacks for profile changes
    - Profile settings application to monitor
    """

    def __init__(self) -> None:
        self._profiles_dir = self._get_profiles_dir()
        self._profiles: dict[str, DeviceProfile] = {}
        self._active_profile_id: str | None = None
        self._callbacks: list[Callable[[DeviceProfile], None]] = []
        self._load_profiles()

    # ── Internal helpers ──

    def _get_profiles_dir(self) -> Path:
        """Get profiles directory path."""
        import os
        appdata = os.getenv("APPDATA", "")
        if not appdata:
            appdata = str(Path.home() / "AppData" / "Roaming")
        profiles_dir = Path(appdata) / "AudioAutoMute" / "profiles"
        profiles_dir.mkdir(parents=True, exist_ok=True)
        return profiles_dir

    def _utc_now(self) -> str:
        """Get current UTC timestamp."""
        return datetime.now(timezone.utc).isoformat()

    def _load_profiles(self) -> None:
        """Load all profiles from disk."""
        self._profiles.clear()
        for profile_file in self._profiles_dir.glob("*.json"):
            try:
                with open(profile_file, encoding="utf-8") as f:
                    data = json.load(f)
                profile = DeviceProfile(**data)
                self._profiles[profile.id] = profile
                if profile.is_default:
                    self._active_profile_id = profile.id
            except Exception as e:
                logger.warning("Failed to load profile %s: %s", profile_file, e)

        # Create default profile if none exists
        if not self._profiles:
            self._create_default_profile()

    def _create_default_profile(self) -> None:
        """Create default profile."""
        default = DeviceProfile(
            id=str(uuid.uuid4()),
            name=_("Default"),
            device_id="",
            device_name_contains="",
            settings={},
            created=self._utc_now(),
            last_used=self._utc_now(),
            is_default=True,
        )
        self._profiles[default.id] = default
        self._active_profile_id = default.id
        self._save_profile(default)

    def _save_profile(self, profile: DeviceProfile) -> None:
        """Save profile to disk."""
        profile_file = self._profiles_dir / f"{profile.id}.json"
        try:
            with open(profile_file, "w", encoding="utf-8") as f:
                json.dump(asdict(profile), f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error("Failed to save profile %s: %s", profile.id, e)

    def _notify_callbacks(self, profile: DeviceProfile) -> None:
        """Notify all registered callbacks of profile change."""
        for callback in self._callbacks:
            try:
                callback(profile)
            except Exception as e:
                logger.error("Profile callback error: %s", e)

    # ── Public API ──

    def add_callback(self, callback: Callable[[DeviceProfile], None]) -> None:
        """Register a callback for profile changes."""
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def remove_callback(self, callback: Callable[[DeviceProfile], None]) -> None:
        """Unregister a callback."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def get_profiles(self) -> list[DeviceProfile]:
        """Get all profiles."""
        return list(self._profiles.values())

    def get_profile(self, profile_id: str) -> DeviceProfile | None:
        """Get profile by ID."""
        return self._profiles.get(profile_id)

    def get_active_profile(self) -> DeviceProfile | None:
        """Get currently active profile."""
        if self._active_profile_id:
            return self._profiles.get(self._active_profile_id)
        return list(self._profiles.values())[0] if self._profiles else None

    def set_active_profile(self, profile_id: str) -> bool:
        """Set active profile and notify callbacks."""
        if profile_id not in self._profiles:
            return False

        # Update last_used
        self._profiles[profile_id].last_used = self._utc_now()
        self._save_profile(self._profiles[profile_id])

        # Update default flag
        for pid, profile in self._profiles.items():
            profile.is_default = (pid == profile_id)
            self._save_profile(profile)

        self._active_profile_id = profile_id
        profile = self._profiles[profile_id]
        self._notify_callbacks(profile)
        logger.info("Active profile switched to: %s", profile.name)
        return True

    def create_profile(self, name: str, device_id: str = "", device_name_contains: str = "",
                       settings: dict[str, Any] | None = None) -> DeviceProfile:
        """Create a new profile."""
        profile = DeviceProfile(
            id=str(uuid.uuid4()),
            name=name,
            device_id=device_id,
            device_name_contains=device_name_contains,
            settings=settings or {},
            created=self._utc_now(),
            last_used=self._utc_now(),
            is_default=False,
        )
        self._profiles[profile.id] = profile
        self._save_profile(profile)
        return profile

    def update_profile(self, profile_id: str, **kwargs) -> DeviceProfile | None:
        """Update profile fields."""
        if profile_id not in self._profiles:
            return None

        profile = self._profiles[profile_id]
        for key, value in kwargs.items():
            if hasattr(profile, key):
                setattr(profile, key, value)

        profile.last_used = self._utc_now()
        self._save_profile(profile)
        return profile

    def delete_profile(self, profile_id: str) -> bool:
        """Delete a profile."""
        if profile_id not in self._profiles:
            return False

        # Don't delete if it's the only profile or default
        if len(self._profiles) <= 1 or self._profiles[profile_id].is_default:
            return False

        profile_file = self._profiles_dir / f"{profile_id}.json"
        try:
            profile_file.unlink(missing_ok=True)
        except Exception as e:
            logger.error("Failed to delete profile file %s: %s", profile_file, e)

        del self._profiles[profile_id]

        # If we deleted the active profile, switch to another
        if self._active_profile_id == profile_id:
            self._active_profile_id = next(iter(self._profiles)) if self._profiles else None

        return True

    def match_profile(self, device_id: str, device_name: str) -> DeviceProfile | None:
        """
        Match a profile for the connected device.
        
        Priority:
        1. Exact device ID match
        2. Name contains match (case-insensitive)
        3. Default profile
        """
        # Exact device ID match
        for profile in self._profiles.values():
            if profile.device_id and profile.device_id == device_id:
                return profile

        # Name contains match
        for profile in self._profiles.values():
            if profile.device_name_contains and profile.device_name_contains.lower() in device_name.lower():
                return profile

        # Return default
        return self.get_active_profile()

    def auto_switch_profile(self, device_id: str, device_name: str,
                            connected: bool) -> DeviceProfile | None:
        """
        Auto-switch profile based on device connection state.
        
        When earphones connect, match and switch to the appropriate profile.
        When they disconnect, switch back to default.
        
        Returns the profile that was switched to, or None if no change.
        """
        if connected:
            profile = self.match_profile(device_id, device_name)
            if profile and profile.id != self._active_profile_id:
                self.set_active_profile(profile.id)
                return profile
        else:
            # When disconnecting, switch back to default if not already
            default = self.get_active_profile()
            if default and not default.is_default:
                # Find the default profile
                for profile in self._profiles.values():
                    if profile.is_default:
                        self.set_active_profile(profile.id)
                        return profile
        return None

    def apply_profile_to_monitor(self, profile: DeviceProfile,
                                 monitor: Any) -> None:
        """
        Apply profile settings to the audio monitor.
        
        Settings that can be applied:
        - mute_new_default_only
        - mute_all_non_earphone_outputs
        - restore_on_earphone_reconnect
        - safe_volume_cap
        - poll_interval
        - notify_on_disconnect
        - battery_check_interval
        - low_battery_threshold
        """
        settings = profile.settings
        if not settings:
            return

        applied = []
        for key, value in settings.items():
            if hasattr(monitor, key):
                try:
                    setattr(monitor, key, value)
                    applied.append(f"{key}={value}")
                except Exception as e:
                    logger.warning("Failed to apply %s=%s: %s", key, value, e)

        if applied:
            logger.info("Applied profile %s settings: %s", profile.name, ", ".join(applied))


# Global instance
_profile_manager: ProfileManager | None = None


def get_profile_manager() -> ProfileManager:
    """Get global ProfileManager instance."""
    global _profile_manager
    if _profile_manager is None:
        _profile_manager = ProfileManager()
    return _profile_manager
