"""
v3 Windows Service - Background service for audio monitoring.
Phase 6 implementation with JSON-RPC IPC, service lifecycle, and integration.
"""
from __future__ import annotations

import argparse
import logging
import sys
import threading
import time
from multiprocessing.connection import Listener
from typing import Any

import comtypes

from ..audio import AudioAutoMuteMonitor
from ..config import (
    BATTERY_CHECK_INTERVAL,
    BATTERY_MONITORING_ENABLED,
    COINIT_MULTITHREADED,
    EARPHONE_DEVICE_ID,
    EARPHONE_DEVICE_NAME,
    LOG_FILE,
    LOG_LEVEL,
    LOW_BATTERY_THRESHOLD,
    LOW_BATTERY_WARNING_ENABLED,
    MUTE_ALL_NON_EARPHONE_OUTPUTS,
    MUTE_NEW_DEFAULT_ONLY,
    NOTIFY_ON_DISCONNECT,
    PAUSE_MEDIA_ON_DISCONNECT,
    POLL_INTERVAL,
    RESTORE_ON_EARPHONE_RECONNECT,
    SAFE_VOLUME_CAP,
)
from ..logger import setup_logger
from .i18n import _
from .profiles import get_profile_manager
from .rules import get_rules_manager

logger = logging.getLogger(__name__)

# IPC Configuration
PIPE_NAME = r"\\.\pipe\AudioAutoMute"
IPC_AUTHKEY = b"AudioAutoMute-v3-IPC"
IPC_CONNECT_TIMEOUT = 5.0
IPC_RECONNECT_BASE_DELAY = 1.0
IPC_RECONNECT_MAX_DELAY = 30.0


class ServiceIPC:
    """
    Handles JSON-RPC 2.0 IPC communication between service and GUI.
    Runs a named pipe listener in a background thread.
    """

    def __init__(self, monitor: AudioAutoMuteMonitor) -> None:
        self._monitor = monitor
        self._listener: Listener | None = None
        self._running = False
        self._thread: threading.Thread | None = None
        self._clients: list[Any] = []

    def start(self) -> None:
        """Start IPC listener."""
        self._running = True
        self._thread = threading.Thread(target=self._listen, daemon=True)
        self._thread.start()
        logger.info("IPC listener started on %s", PIPE_NAME)

    def _listen(self) -> None:
        """Listen for incoming connections."""
        while self._running:
            try:
                self._listener = Listener(PIPE_NAME, authkey=IPC_AUTHKEY)
                logger.debug("IPC listener waiting for connections...")
                while self._running:
                    try:
                        conn = self._listener.accept()
                        logger.debug("IPC connection accepted")
                        client_thread = threading.Thread(
                            target=self._handle_connection, args=(conn,), daemon=True
                        )
                        client_thread.start()
                    except Exception as e:
                        if self._running:
                            logger.error("IPC accept error: %s", e)
                            time.sleep(0.5)
            except Exception as e:
                if self._running:
                    logger.error("IPC listener error: %s", e)
                    time.sleep(1)

    def _handle_connection(self, conn: Any) -> None:
        """Handle a single client connection."""
        self._clients.append(conn)
        try:
            while self._running:
                try:
                    raw = conn.recv()
                    if not isinstance(raw, dict):
                        continue

                    response = self._process_request(raw)
                    conn.send(response)
                except EOFError:
                    break
                except Exception as e:
                    logger.error("IPC request error: %s", e)
                    try:
                        conn.send({"jsonrpc": "2.0", "error": str(e), "id": None})
                    except Exception:
                        break
        finally:
            try:
                self._clients.remove(conn)
            except ValueError:
                pass
            conn.close()

    def _process_request(self, request: dict[str, Any]) -> dict[str, Any]:
        """Process JSON-RPC 2.0 request."""
        cmd = request.get("cmd", request.get("method"))
        params = request.get("params", {})
        req_id = request.get("id")

        try:
            if cmd == "get_state" or cmd == "audio.get_state":
                result = self._handle_get_state()
            elif cmd == "set_mute" or cmd == "audio.set_mute":
                result = self._handle_set_mute(params.get("muted", False))
            elif cmd == "get_profiles" or cmd == "profile.get_profiles":
                result = self._handle_get_profiles()
            elif cmd == "set_profile" or cmd == "profile.set_profile":
                result = self._handle_set_profile(params.get("profile_id"))
            elif cmd == "get_rules" or cmd == "rule.get_rules":
                result = self._handle_get_rules()
            elif cmd == "set_rule_enabled" or cmd == "rule.set_rule_enabled":
                result = self._handle_set_rule_enabled(
                    params.get("rule_id"), params.get("enabled", False)
                )
            elif cmd == "ping":
                result = {"status": "ok"}
            else:
                result = {"error": f"Unknown command: {cmd}"}

            return {
                "jsonrpc": "2.0",
                "result": result,
                "id": req_id,
            }
        except Exception as e:
            logger.error("RPC error processing %s: %s", cmd, e)
            return {
                "jsonrpc": "2.0",
                "error": str(e),
                "id": req_id,
            }

    def _handle_get_state(self) -> dict[str, Any]:
        """Get current monitor state."""
        if not self._monitor:
            return {"error": "Monitor not initialized"}

        return {
            "earphone_connected": self._monitor.was_earphone_active_or_default,
            "earphone_name": self._monitor.tracked_earphone_name,
            "battery": self._monitor.battery_info.summary_str()
            if self._monitor.battery_info
            else None,
            "muted": getattr(self._monitor, "_muted", False),
            "protection_status": (
                "armed"
                if self._monitor.was_earphone_active_or_default
                else "standby"
            ),
        }

    def _handle_set_mute(self, muted: bool) -> dict[str, Any]:
        """Set mute state via monitor."""
        if not self._monitor:
            return {"error": "Monitor not initialized"}

        try:
            from ..audio.devices import get_default_render_device
            from ..audio.mute import mute_endpoint, restore_endpoint

            def_id, def_name = get_default_render_device(self._monitor.enumerator)
            if def_id:
                if muted:
                    mute_endpoint(
                        self._monitor.enumerator,
                        def_id,
                        def_name or "Unknown",
                        self._monitor.saved_device_states,
                        logger,
                        safe_volume_cap=self._monitor.safe_volume_cap,
                    )
                else:
                    restore_endpoint(
                        self._monitor.enumerator,
                        def_id,
                        self._monitor.saved_device_states,
                        logger,
                    )
                self._monitor.was_earphone_active_or_default = not muted
                return {"success": True, "muted": muted}
        except Exception as e:
            logger.error("Failed to set mute: %s", e)
            return {"error": str(e)}

        return {"error": "No default device found"}

    def _handle_get_profiles(self) -> dict[str, Any]:
        """Get available profiles."""
        profile_mgr = get_profile_manager()
        profiles = []
        for p in profile_mgr.get_profiles():
            profiles.append(
                {
                    "id": p.id,
                    "name": p.name,
                    "device_id": p.device_id,
                    "device_name_contains": p.device_name_contains,
                    "is_default": p.is_default,
                }
            )
        return {"profiles": profiles}

    def _handle_set_profile(self, profile_id: str) -> dict[str, Any]:
        """Set active profile."""
        profile_mgr = get_profile_manager()
        if profile_mgr.set_active_profile(profile_id):
            profile = profile_mgr.get_active_profile()
            if profile and self._monitor:
                profile_mgr.apply_profile_to_monitor(profile, self._monitor)
            return {"success": True, "profile_id": profile_id}
        return {"error": "Profile not found"}

    def _handle_get_rules(self) -> dict[str, Any]:
        """Get active rules."""
        rules_mgr = get_rules_manager()
        rules = []
        for r in rules_mgr.get_rules():
            rules.append(
                {
                    "id": r.id,
                    "name": r.name,
                    "enabled": r.enabled,
                    "trigger_type": r.trigger_type,
                }
            )
        return {"rules": rules}

    def _handle_set_rule_enabled(self, rule_id: str, enabled: bool) -> dict[str, Any]:
        """Enable/disable a rule."""
        rules_mgr = get_rules_manager()
        if rules_mgr.set_rule_enabled(rule_id, enabled):
            return {"success": True, "rule_id": rule_id, "enabled": enabled}
        return {"error": "Rule not found"}

    def broadcast_state_change(self, state: dict[str, Any]) -> None:
        """Broadcast state change to all connected clients."""
        message = {"jsonrpc": "2.0", "method": "state_changed", "params": state}
        disconnected = []
        for conn in self._clients:
            try:
                conn.send(message)
            except Exception:
                disconnected.append(conn)
        for conn in disconnected:
            try:
                self._clients.remove(conn)
            except ValueError:
                pass
            try:
                conn.close()
            except Exception:
                pass

    def stop(self) -> None:
        """Stop IPC listener."""
        self._running = False
        if self._listener:
            try:
                self._listener.close()
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)


class ServiceApplication:
    """Main service application."""

    def __init__(self) -> None:
        self._monitor: AudioAutoMuteMonitor | None = None
        self._ipc: ServiceIPC | None = None
        self._shutdown_event = threading.Event()
        self._rules_thread: threading.Thread | None = None
        self._rules_running = False

    def run(self) -> int:
        """Run the service."""
        logger = setup_logger(LOG_LEVEL, LOG_FILE)
        logger.info(_("Starting Audio Auto-Mute Guardian service..."))

        # Initialize COM
        try:
            comtypes.CoInitializeEx(COINIT_MULTITHREADED)
        except OSError as e:
            if "Cannot change thread mode" not in str(e):
                raise

        # Create monitor
        self._monitor = AudioAutoMuteMonitor(
            earphone_name=EARPHONE_DEVICE_NAME,
            earphone_id=EARPHONE_DEVICE_ID,
            mute_new_default_only=MUTE_NEW_DEFAULT_ONLY,
            mute_all_non_earphone=MUTE_ALL_NON_EARPHONE_OUTPUTS,
            restore_on_reconnect=RESTORE_ON_EARPHONE_RECONNECT,
            pause_media=PAUSE_MEDIA_ON_DISCONNECT,
            notify_on_disconnect=NOTIFY_ON_DISCONNECT,
            safe_volume_cap=SAFE_VOLUME_CAP,
            battery_monitoring_enabled=BATTERY_MONITORING_ENABLED,
            battery_check_interval=BATTERY_CHECK_INTERVAL,
            low_battery_warning_enabled=LOW_BATTERY_WARNING_ENABLED,
            low_battery_threshold=LOW_BATTERY_THRESHOLD,
            logger=logger,
        )

        self._monitor.initialize_state()
        self._monitor.register_callbacks()

        # Start IPC
        self._ipc = ServiceIPC(self._monitor)
        self._ipc.start()

        # Start rules evaluation thread
        self._start_rules_thread()

        # Signal handling
        import signal

        def signal_handler(signum, frame):
            logger.info(_("Service stop signal received. Initiating clean shutdown..."))
            self._shutdown_event.set()

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        logger.info(_("Audio Auto-Mute Guardian service running."))

        try:
            while not self._shutdown_event.is_set():
                if self._shutdown_event.wait(timeout=POLL_INTERVAL):
                    break
                self._monitor.heartbeat_check()
        except (KeyboardInterrupt, SystemExit):
            logger.info(_("Service interrupted."))
        finally:
            logger.info(_("Stopping service..."))
            self._stop_rules_thread()
            if self._ipc:
                self._ipc.stop()
            if self._monitor:
                self._monitor.unregister_callbacks()
            comtypes.CoUninitialize()
            logger.info(_("Service stopped cleanly."))

        return 0

    def _start_rules_thread(self) -> None:
        """Start background thread for rules evaluation."""
        self._rules_running = True
        self._rules_thread = threading.Thread(target=self._rules_loop, daemon=True)
        self._rules_thread.start()
        logger.debug("Rules evaluation thread started")

    def _stop_rules_thread(self) -> None:
        """Stop rules evaluation thread."""
        self._rules_running = False
        if self._rules_thread and self._rules_thread.is_alive():
            self._rules_thread.join(timeout=2.0)

    def _rules_loop(self) -> None:
        """Background loop for evaluating rules."""
        import time as _time

        while self._rules_running:
            try:
                self._evaluate_rules_once()
            except Exception as e:
                logger.error("Rules evaluation error: %s", e)

            # Evaluate every 10 seconds
            _time.sleep(10)

    def _evaluate_rules_once(self) -> None:
        """Evaluate rules once against current context."""
        if not self._monitor:
            return

        rules_mgr = get_rules_manager()
        profile_mgr = get_profile_manager()

        # Build context
        earphone_active = False
        if self._monitor.tracked_earphone_id:
            from ..audio.devices import is_device_active

            earphone_active = is_device_active(
                self._monitor.enumerator, self._monitor.tracked_earphone_id
            )

        context = {
            "earphones_connected": earphone_active,
            "focus_assist_state": "off",  # Would need Windows API
            "running_processes": [],  # Would need process enumeration
            "power_state": "ac",  # Would need power API
        }

        # Evaluate rules
        matches = rules_mgr.evaluate_rules(context)

        # Execute matched rules
        executor = RuleExecutor(self._monitor, logger)
        for rule in matches:
            executor.mute_speakers(rule.name, context)
            if rule.action.get("pause_media"):
                executor.pause_media(rule.name, context)
            if rule.action.get("notify"):
                executor.notify(rule.name, context)

        # Broadcast state change via IPC
        if self._ipc:
            state = {
                "earphone_connected": earphone_active,
                "earphone_name": self._monitor.tracked_earphone_name,
                "protection_status": (
                    "armed"
                    if self._monitor.was_earphone_active_or_default
                    else "standby"
                ),
                "battery": self._monitor.battery_info.summary_str()
                if self._monitor.battery_info
                else None,
            }
            self._ipc.broadcast_state_change(state)


def install_service() -> int:
    """Install the service using NSSM."""
    import subprocess

    try:
        exe_path = sys.executable
        script_path = __file__

        # Install service using NSSM
        subprocess.run(
            [
                "nssm.exe",
                "install",
                "AudioAutoMuteService",
                exe_path,
                "service_module",
            ],
            check=True,
            capture_output=True,
        )

        # Set description
        subprocess.run(
            [
                "nssm.exe",
                "set",
                "AudioAutoMuteService",
                "Description",
                "Audio Auto-Mute Guardian background service",
            ],
            check=True,
            capture_output=True,
        )

        # Set start type to automatic
        subprocess.run(
            [
                "nssm.exe",
                "set",
                "AudioAutoMuteService",
                "Start",
                "SERVICE_AUTO_START",
            ],
            check=True,
            capture_output=True,
        )

        logger.info("Service installed successfully")
        return 0
    except subprocess.CalledProcessError as e:
        logger.error("Failed to install service: %s", e)
        return 1
    except FileNotFoundError:
        logger.error("NSSM not found. Please install NSSM or ensure it's in PATH.")
        return 1


def uninstall_service() -> int:
    """Uninstall the service."""
    import subprocess

    try:
        subprocess.run(
            ["nssm.exe", "remove", "AudioAutoMuteService", "confirm"],
            check=True,
            capture_output=True,
        )
        logger.info("Service uninstalled successfully")
        return 0
    except subprocess.CalledProcessError as e:
        logger.error("Failed to uninstall service: %s", e)
        return 1


def start_service() -> int:
    """Start the service."""
    import subprocess

    try:
        subprocess.run(
            ["sc.exe", "start", "AudioAutoMuteService"], check=True, capture_output=True
        )
        return 0
    except subprocess.CalledProcessError:
        return 1


def stop_service() -> int:
    """Stop the service."""
    import subprocess

    try:
        subprocess.run(
            ["sc.exe", "stop", "AudioAutoMuteService"], check=True, capture_output=True
        )
        return 0
    except subprocess.CalledProcessError:
        return 1


def main() -> int:
    """Main entry point for service mode."""
    parser = argparse.ArgumentParser(
        description=_("Audio Auto-Mute Guardian Service")
    )
    parser.add_argument(
        "command",
        nargs="?",
        choices=["install", "uninstall", "start", "stop", "run"],
        default="run",
        help=_("Service command"),
    )
    args = parser.parse_args()

    if args.command == "install":
        return install_service()
    elif args.command == "uninstall":
        return uninstall_service()
    elif args.command == "start":
        return start_service()
    elif args.command == "stop":
        return stop_service()
    else:
        # Run service
        app = ServiceApplication()
        return app.run()


if __name__ == "__main__":
    sys.exit(main())
