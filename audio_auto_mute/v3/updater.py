"""
v3 Auto-Updater - Check GitHub Releases and install updates.
Placeholder implementation for Phase 0.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.request import Request, urlopen

from .i18n import _

logger = logging.getLogger(__name__)


@dataclass
class ReleaseInfo:
    """Release information from GitHub."""
    version: str
    tag_name: str
    name: str
    body: str
    published_at: str
    assets: list
    html_url: str
    prerelease: bool


class AutoUpdater:
    """
    Checks for updates from GitHub Releases and installs them.
    """

    def __init__(self, current_version: str = "3.0.0",
                 repo_owner: str = "farmanullah1",
                 repo_name: str = "audio-auto-mute-Python",
                 check_interval_hours: int = 24) -> None:
        self._current_version = current_version
        self._repo_owner = repo_owner
        self._repo_name = repo_name
        self._check_interval = check_interval_hours * 3600
        self._api_url = f"https://api.github.com/repos/{repo_owner}/{repo_name}/releases/latest"
        self._thread: threading.Thread | None = None
        self._running = False
        self._last_check = 0
        self._latest_release: ReleaseInfo | None = None
        self._update_available = False
        self._callback: callable | None = None

    def set_update_callback(self, callback: callable) -> None:
        """Set callback when update is available."""
        self._callback = callback

    def check_now(self) -> bool:
        """Check for updates immediately. Returns True if update available."""
        try:
            headers = {
                "Accept": "application/vnd.github.v3+json",
                "User-Agent": "AudioAutoMuteGuardian/3.0.0",
            }
            req = Request(self._api_url, headers=headers)

            with urlopen(req, timeout=10) as response:
                data = json.load(response)

            self._latest_release = ReleaseInfo(
                version=data["tag_name"].lstrip("v"),
                tag_name=data["tag_name"],
                name=data["name"] or data["tag_name"],
                body=data["body"] or "",
                published_at=data["published_at"],
                assets=data["assets"],
                html_url=data["html_url"],
                prerelease=data["prerelease"],
            )

            self._last_check = time.time()

            # Compare versions
            if self._is_newer(self._latest_release.version, self._current_version):
                self._update_available = True
                logger.info(_("Update available: %s (current: %s)"), self._latest_release.version, self._current_version)
                if self._callback:
                    self._callback(self._latest_release)
                return True
            else:
                self._update_available = False
                logger.info(_("No update available. Current: %s, Latest: %s"), self._current_version, self._latest_release.version)
                return False

        except Exception as e:
            logger.error("Update check failed: %s", e)
            return False

    def _is_newer(self, latest: str, current: str) -> bool:
        """Compare semantic versions."""
        try:
            latest_parts = [int(x) for x in latest.split(".")]
            current_parts = [int(x) for x in current.split(".")]

            # Pad shorter version
            max_len = max(len(latest_parts), len(current_parts))
            latest_parts += [0] * (max_len - len(latest_parts))
            current_parts += [0] * (max_len - len(current_parts))

            return latest_parts > current_parts
        except Exception:
            return False

    def get_latest_release(self) -> ReleaseInfo | None:
        """Get latest release info."""
        return self._latest_release

    def is_update_available(self) -> bool:
        """Check if update is available."""
        return self._update_available

    def download_installer(self, dest_path: Path | None = None) -> Path | None:
        """Download the installer from the latest release."""
        if not self._latest_release:
            return None

        # Find the installer asset
        installer_asset = None
        for asset in self._latest_release.assets:
            if asset["name"].endswith("_Setup_") and asset["name"].endswith(".exe"):
                installer_asset = asset
                break

        if not installer_asset:
            logger.error("No installer asset found in release")
            return None

        download_url = installer_asset["browser_download_url"]
        expected_sha256 = None

        # Look for SHA256 asset
        for asset in self._latest_release.assets:
            if asset["name"].endswith(".sha256"):
                try:
                    with urlopen(asset["browser_download_url"], timeout=10) as resp:
                        expected_sha256 = resp.read().decode().strip().split()[0]
                except Exception:
                    pass

        if dest_path is None:
            dest_path = Path(os.getenv("TEMP", ".")) / installer_asset["name"]

        logger.info(_("Downloading installer from %s"), download_url)

        try:
            with urlopen(download_url, timeout=60) as response, open(dest_path, "wb") as f:
                while True:
                    chunk = response.read(8192)
                    if not chunk:
                        break
                    f.write(chunk)

            # Verify checksum
            if expected_sha256:
                actual_sha256 = self._compute_sha256(dest_path)
                if actual_sha256 != expected_sha256:
                    logger.error("Checksum mismatch! Expected %s, got %s", expected_sha256, actual_sha256)
                    dest_path.unlink(missing_ok=True)
                    return None

            logger.info(_("Installer downloaded to %s"), dest_path)
            return dest_path

        except Exception as e:
            logger.error("Download failed: %s", e)
            if dest_path and dest_path.exists():
                dest_path.unlink(missing_ok=True)
            return None

    def _compute_sha256(self, file_path: Path) -> str:
        """Compute SHA256 of file."""
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

    def install_update(self, installer_path: Path, silent: bool = True) -> bool:
        """Run the installer to update the application."""
        if not installer_path.exists():
            logger.error("Installer not found: %s", installer_path)
            return False

        logger.info(_("Installing update from %s"), installer_path)

        try:
            args = [str(installer_path)]
            if silent:
                args.append("/SILENT")
            args.append("/NORESTART")

            # Run installer
            result = subprocess.run(args, check=False, capture_output=True, text=True, timeout=120)

            if result.returncode == 0:
                logger.info(_("Update installed successfully"))
                return True
            else:
                logger.error("Installer failed with code %d: %s", result.returncode, result.stderr)
                return False

        except subprocess.TimeoutExpired:
            logger.error("Installer timed out")
            return False
        except Exception as e:
            logger.error("Installation failed: %s", e)
            return False

    def start_background_check(self) -> None:
        """Start periodic background update checks."""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(target=self._background_check, daemon=True)
        self._thread.start()
        logger.info("Background update checker started")

    def _background_check(self) -> None:
        """Background thread for periodic checks."""
        # Initial check after 30 seconds
        time.sleep(30)
        self.check_now()

        while self._running:
            time.sleep(self._check_interval)
            if self._running:
                self.check_now()

    def stop_background_check(self) -> None:
        """Stop background update checks."""
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)


# Global instance
_updater: AutoUpdater | None = None


def get_updater(current_version: str = "3.0.0") -> AutoUpdater:
    """Get global AutoUpdater instance."""
    global _updater
    if _updater is None:
        _updater = AutoUpdater(current_version=current_version)
    return _updater
