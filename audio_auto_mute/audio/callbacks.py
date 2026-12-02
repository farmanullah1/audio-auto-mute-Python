"""
Windows Core Audio notification callbacks for Audio Auto-Mute Guardian.
"""
import comtypes
import logging
import threading
from typing import Optional, Tuple, Union, List, Dict

from pycaw.callbacks import MMNotificationClient
from pycaw.pycaw import AudioUtilities, IMMDeviceEnumerator

from ..config import (
    EARPHONE_KEYWORDS,
    SavedDeviceState,
    EARPHONE_DEVICE_NAME,
    EARPHONE_DEVICE_ID,
    MUTE_NEW_DEFAULT_ONLY,
    MUTE_ALL_NON_EARPHONE_OUTPUTS,
    RESTORE_ON_EARPHONE_RECONNECT,
    PAUSE_MEDIA_ON_DISCONNECT,
    NOTIFY_ON_DISCONNECT,
    SAFE_VOLUME_CAP,
    BATTERY_MONITORING_ENABLED,
    BATTERY_CHECK_INTERVAL,
    LOW_BATTERY_WARNING_ENABLED,
    LOW_BATTERY_THRESHOLD,
)
from ..logger import setup_logger
from ..audio.devices import (
    get_friendly_name,
    get_device_state,
    is_device_active,
    get_default_render_device,
)
from ..audio.mute import mute_endpoint, restore_endpoint
from ..battery.monitor import EarphoneBatteryInfo, get_history_buffer
from ..battery.query import query_bluetooth_battery
from ..notifications import trigger_media_pause, show_desktop_notification


class AudioAutoMuteMonitor(MMNotificationClient):
    """
    Event-driven Windows Core Audio notification listener.
    Inherits from MMNotificationClient to receive direct COM callbacks from Windows.
    """

    def __init__(
        self,
        earphone_name: Optional[Union[str, List[str]]] = None,
        earphone_id: Optional[str] = None,
        mute_new_default_only: bool = True,
        mute_all_non_earphone: bool = False,
        restore_on_reconnect: bool = False,
        pause_media: bool = False,
        notify_on_disconnect: bool = NOTIFY_ON_DISCONNECT,
        safe_volume_cap: Optional[int] = SAFE_VOLUME_CAP,
        battery_monitoring_enabled: bool = BATTERY_MONITORING_ENABLED,
        battery_check_interval: float = BATTERY_CHECK_INTERVAL,
        low_battery_warning_enabled: bool = LOW_BATTERY_WARNING_ENABLED,
        low_battery_threshold: int = LOW_BATTERY_THRESHOLD,
        logger: Optional[logging.Logger] = None,
    ):
        super().__init__()
        self.target_earphone_name = earphone_name
        self.target_earphone_id = earphone_id
        self.mute_new_default_only = mute_new_default_only
        self.mute_all_non_earphone = mute_all_non_earphone
        self.restore_on_reconnect = restore_on_reconnect
        self.pause_media = pause_media
        self.notify_on_disconnect = notify_on_disconnect
        self.safe_volume_cap = safe_volume_cap
        self.battery_monitoring_enabled = battery_monitoring_enabled
        self.battery_check_interval = battery_check_interval
        self.low_battery_warning_enabled = low_battery_warning_enabled
        self.low_battery_threshold = low_battery_threshold
        self.logger = logger or logging.getLogger("AudioAutoMute")

        self.enumerator = AudioUtilities.GetDeviceEnumerator()
        self._cv = threading.Condition()
        self._is_registered = False

        # State tracking
        self.tracked_earphone_id: Optional[str] = None
        self.tracked_earphone_name: Optional[str] = None
        self.last_default_id: Optional[str] = None
        self.last_default_name: Optional[str] = None
        self.was_earphone_active_or_default: bool = False
        self.saved_device_states: Dict[str, SavedDeviceState] = {}

        # Battery tracking
        self.battery_info: EarphoneBatteryInfo = EarphoneBatteryInfo()
        self._last_battery_check_time: float = 0.0
        self._warned_low_battery: Dict[str, int] = {}

    def discover_tracked_earphone(self) -> Tuple[Optional[str], Optional[str]]:
        """
        Discovers the earphone device using configured ID, configured Name,
        or automatic heuristic detection. Supports multiple target names.
        """
        collection = self.enumerator.EnumAudioEndpoints(0, 0x0000000F)
        count = collection.GetCount()
        candidates: List[Tuple[str, str, int]] = []

        for i in range(count):
            try:
                imm = collection.Item(i)
                dev = AudioUtilities.CreateDevice(imm)
                candidates.append((dev.id, dev.FriendlyName, imm.GetState()))
            except (comtypes.COMError, OSError):
                continue

        # 1. Match by exact ID if configured
        if self.target_earphone_id:
            for dev_id, name, state in candidates:
                if dev_id.strip() == self.target_earphone_id.strip():
                    return dev_id, name

        # 2. Match by configured Name(s) if specified
        if self.target_earphone_name:
            target_list = (
                [self.target_earphone_name]
                if isinstance(self.target_earphone_name, str)
                else self.target_earphone_name
            )
            # Pass 1: Prioritize Active endpoints (State 1 = Active / connected)
            for target in target_list:
                target_lower = target.lower().strip()
                for dev_id, name, state in candidates:
                    if state == 1 and target_lower in name.lower():
                        return dev_id, name

            # Pass 2: Fallback to any state (e.g. Unplugged / Standby)
            for target in target_list:
                target_lower = target.lower().strip()
                for dev_id, name, state in candidates:
                    if target_lower in name.lower():
                        return dev_id, name

        # 3. Auto-detect from current default device if it contains earphone keywords
        cur_def_id, cur_def_name = get_default_render_device(self.enumerator)
        if cur_def_id and cur_def_name:
            cur_def_lower = cur_def_name.lower()
            if any(kw in cur_def_lower for kw in EARPHONE_KEYWORDS):
                return cur_def_id, cur_def_name

        # 4. Auto-detect from paired/connected devices
        # Prioritize wireless/Bluetooth earphones over motherboard audio chips
        generic_chips = ("realtek", "high definition audio", "intel(r)", "amd ")

        # 4a. Active (State 1) devices matching earphone keywords, NOT generic motherboard chips
        for dev_id, name, state in candidates:
            if state == 1:
                name_lower = name.lower()
                if any(kw in name_lower for kw in EARPHONE_KEYWORDS) and not any(chip in name_lower for chip in generic_chips):
                    return dev_id, name

        # 4b. Unplugged/Standby (State 8) devices matching earphone keywords, NOT generic motherboard chips
        for dev_id, name, state in candidates:
            if state == 8:
                name_lower = name.lower()
                if any(kw in name_lower for kw in EARPHONE_KEYWORDS) and not any(chip in name_lower for chip in generic_chips):
                    return dev_id, name

        # 4c. Any Active device matching earphone keywords
        for dev_id, name, state in candidates:
            if state == 1:
                name_lower = name.lower()
                if any(kw in name_lower for kw in EARPHONE_KEYWORDS):
                    return dev_id, name

        # 4d. Fallback across all states
        for dev_id, name, state in candidates:
            name_lower = name.lower()
            if any(kw in name_lower for kw in EARPHONE_KEYWORDS):
                return dev_id, name

        return None, None

    def initialize_state(self):
        """Initializes the baseline audio state upon startup."""
        with self._cv:
            cur_def_id, cur_def_name = get_default_render_device(self.enumerator)
            self.last_default_id = cur_def_id
            self.last_default_name = cur_def_name

            # Discover earphone
            earphone_id, earphone_name = self.discover_tracked_earphone()
            self.tracked_earphone_id = earphone_id
            self.tracked_earphone_name = earphone_name

            if self.tracked_earphone_id:
                earphone_active = is_device_active(self.enumerator, self.tracked_earphone_id)
                is_default = (self.last_default_id == self.tracked_earphone_id)
                self.was_earphone_active_or_default = earphone_active or is_default

                status_str = "ACTIVE (Connected)" if earphone_active else "STANDBY (Disconnected / Unplugged)"
                self.logger.info("Monitored Earphone: '%s' [%s]", self.tracked_earphone_name, status_str)
                if is_default:
                    self.logger.info("[ARMED] Earphones are currently the default playback device.")
                elif earphone_active:
                    self.logger.info("[ARMED] Earphones are connected and ready.")
                else:
                    self.logger.info("[STANDBY] Waiting for earphones to connect...")
            else:
                self.was_earphone_active_or_default = False
                self.logger.warning("No earphone device identified yet.")
                self.logger.warning("Connect your wireless earphones or configure EARPHONE_DEVICE_NAME.")

            self.logger.info("Current default playback output: '%s'", self.last_default_name or "None")

            # Initial battery query
            if self.battery_monitoring_enabled:
                self.refresh_battery(force=True)

    def check_low_battery_warnings(self, info: EarphoneBatteryInfo):
        """
        Evaluates battery levels against LOW_BATTERY_THRESHOLD.
        Emits warnings once when threshold is breached; suppresses spam until recharged.
        """
        if not self.low_battery_warning_enabled or not info.is_live:
            return

        checks = [
            ("Left earbud", info.left),
            ("Right earbud", info.right),
            ("Charging case", info.case),
            ("Wireless earphone", info.overall),
        ]

        for label, val in checks:
            if val is None:
                continue
            if val <= self.low_battery_threshold:
                last_warned = self._warned_low_battery.get(label)
                if last_warned is None or val < last_warned - 5:
                    self.logger.warning("WARNING: %s battery is low: %d%%", label, val)
                    self._warned_low_battery[label] = val
            else:
                if label in self._warned_low_battery and val > self.low_battery_threshold + 5:
                    del self._warned_low_battery[label]

    def refresh_battery(self, force: bool = False) -> EarphoneBatteryInfo:
        """
        Safely queries Windows Bluetooth PnP properties for battery percentage.
        Guaranteed never to throw or interrupt audio auto-mute functionality.
        """
        if not self.battery_monitoring_enabled:
            return self.battery_info

        import time
        now = time.monotonic()
        if not force and (now - self._last_battery_check_time < self.battery_check_interval):
            return self.battery_info

        self._last_battery_check_time = now

        try:
            candidates: List[str] = []
            if self.target_earphone_name:
                if isinstance(self.target_earphone_name, str):
                    candidates.append(self.target_earphone_name)
                else:
                    candidates.extend(self.target_earphone_name)
            if self.tracked_earphone_name and self.tracked_earphone_name not in candidates:
                candidates.append(self.tracked_earphone_name)

            new_info = query_bluetooth_battery(
                target_names=candidates if candidates else None,
                logger=self.logger,
            )

            earphone_active = False
            if self.tracked_earphone_id:
                earphone_active = is_device_active(self.enumerator, self.tracked_earphone_id)
            new_info.is_live = earphone_active

            # Preserve last known values if disconnected
            if not new_info.is_live:
                if new_info.overall is None and self.battery_info.overall is not None:
                    new_info.overall = self.battery_info.overall
                if new_info.left is None and self.battery_info.left is not None:
                    new_info.left = self.battery_info.left
                if new_info.right is None and self.battery_info.right is not None:
                    new_info.right = self.battery_info.right
                if new_info.case is None and self.battery_info.case is not None:
                    new_info.case = self.battery_info.case

            # Check if levels changed significantly
            changed = (
                new_info.overall != self.battery_info.overall or
                new_info.left != self.battery_info.left or
                new_info.right != self.battery_info.right or
                new_info.case != self.battery_info.case or
                new_info.is_live != self.battery_info.is_live
            )

            self.battery_info = new_info

            # Add to history buffer for charts
            get_history_buffer().add(new_info)

            if changed and (new_info.overall is not None or new_info.left is not None or new_info.right is not None or new_info.case is not None):
                self.logger.info("Battery status: %s", new_info.summary_str())

            self.check_low_battery_warnings(new_info)
            return self.battery_info
        except Exception as e:
            self.logger.debug("Battery refresh note: %s", e)
            return self.battery_info

    def format_status_display(self) -> str:
        """Generates the comprehensive status display matching Section 19 layout."""
        earphone_active = is_device_active(self.enumerator, self.tracked_earphone_id) if self.tracked_earphone_id else False
        conn_str = "Connected" if earphone_active else "Disconnected"

        cur_def_id, cur_def_name = get_default_render_device(self.enumerator)
        def_name = cur_def_name or "None"
        def_status = "Active" if cur_def_id else "Inactive"

        b = self.battery_info
        left_str = b.format_percentage(b.left)
        right_str = b.format_percentage(b.right)
        case_str = b.format_percentage(b.case)
        overall_str = b.format_percentage(b.overall)

        lines = [
            "=" * 50,
            " Windows Wireless Earphone Monitor",
            "=" * 50,
            "",
            "Application: Running",
            "Persistence: Disabled",
            "Startup:     Disabled",
            "Admin:       Not required",
            "",
            "Earphones",
            "-" * 50,
            f"Connection:       {conn_str}",
            f"Device:           {self.tracked_earphone_name or 'Auto-Detect'}",
            f"Left Earbud:      {left_str}",
            f"Right Earbud:     {right_str}",
            f"Charging Case:    {case_str}",
        ]
        if b.overall is not None or (b.left is None and b.right is None and b.case is None):
            lines.append(f"Overall Battery:  {overall_str}")

        if any(c is not None for c in (b.charging_left, b.charging_right, b.charging_case, b.charging_overall)):
            lines.append("")
            lines.append("Charging:")
            if b.charging_left is not None:
                lines.append(f"Left:            {b.format_charging(b.charging_left)}")
            if b.charging_right is not None:
                lines.append(f"Right:           {b.format_charging(b.charging_right)}")
            if b.charging_case is not None:
                lines.append(f"Case:            {b.format_charging(b.charging_case)}")
            if b.charging_overall is not None and b.charging_left is None and b.charging_right is None:
                lines.append(f"Overall:         {b.format_charging(b.charging_overall)}")

        lines.extend([
            "",
            "Default Output",
            "-" * 50,
            f"Device:           {def_name}",
            f"Status:           {def_status}",
            "",
            "Audio Protection",
            "-" * 50,
            f"Status:           {'Armed' if self.was_earphone_active_or_default else 'Standby'}",
            f"Mute-on-disconnect: {'Enabled' if self.mute_new_default_only else 'Disabled'}",
            f"Desktop Notification: {'Enabled' if self.notify_on_disconnect else 'Disabled'}",
            f"Safe Volume Cap:   {f'{self.safe_volume_cap}%' if self.safe_volume_cap is not None else 'Disabled'}",
            "",
            "Battery Monitor",
            "-" * 50,
            f"Status:           {'Active' if self.battery_monitoring_enabled else 'Disabled'}",
            f"Refresh interval: {int(self.battery_check_interval)} seconds",
            "",
            "Waiting for changes...",
            "=" * 50,
        ])
        return "\n".join(lines)

    def register_callbacks(self):
        """Registers the IMMNotificationClient COM callback with Windows Core Audio."""
        with self._cv:
            if not self._is_registered:
                self.enumerator.RegisterEndpointNotificationCallback(self)
                self._is_registered = True
                self.logger.info("Registered Windows Core Audio event notifications.")

    def unregister_callbacks(self):
        """Safely unregisters the COM callback."""
        with self._cv:
            if self._is_registered:
                try:
                    self.enumerator.UnregisterEndpointNotificationCallback(self)
                except Exception as e:
                    self.logger.debug("Callback unregister note: %s", e)
                finally:
                    self._is_registered = False
                    self.logger.info("Unregistered Windows Core Audio event notifications.")

    # --------------------------------------------------------------------------
    # COM Event Callbacks (Invoked asynchronously by Windows on system thread)
    # --------------------------------------------------------------------------

    def on_default_device_changed(self, flow: str, flow_id: int, role: str, role_id: int, default_device_id: str):
        """Fired by Windows Core Audio when the default audio endpoint changes."""
        # We only monitor audio playback (flow_id == 0: eRender)
        if flow_id != 0:
            return

        with self._cv:
            self._process_state_transition(
                trigger_reason=f"Windows default device changed (role={role})",
                new_default_id=default_device_id
            )

    def on_device_state_changed(self, device_id: str, new_state: str, new_state_id: int):
        """Fired by Windows Core Audio when an audio endpoint changes state."""
        with self._cv:
            # If the state change involves our monitored earphone, process immediately
            if self.tracked_earphone_id and device_id == self.tracked_earphone_id:
                self.logger.info(
                    "Earphone state transitioned to: %s (code=%d)",
                    new_state,
                    new_state_id
                )
                self._process_state_transition(
                    trigger_reason=f"Earphone hardware state changed to {new_state}"
                )
            elif not self.tracked_earphone_id:
                # If we hadn't found an earphone earlier, check if a newly active device is one
                self.tracked_earphone_id, self.tracked_earphone_name = self.discover_tracked_earphone()
                if self.tracked_earphone_id:
                    self.logger.info("Newly discovered earphone device: '%s'", self.tracked_earphone_name)
                    self._process_state_transition(trigger_reason="Earphone discovered")

    def on_device_added(self, added_device_id: str):
        """Fired when an audio device is installed or plugged in."""
        with self._cv:
            if not self.tracked_earphone_id:
                self.tracked_earphone_id, self.tracked_earphone_name = self.discover_tracked_earphone()

    def on_device_removed(self, removed_device_id: str):
        """Fired when an audio device is removed from the system."""
        with self._cv:
            if removed_device_id == self.tracked_earphone_id:
                self.logger.warning("Monitored earphone endpoint removed from system.")
                self._process_state_transition(trigger_reason="Earphone endpoint removed")

    # --------------------------------------------------------------------------
    # Core Transition & Safety Logic
    # --------------------------------------------------------------------------

    def _process_state_transition(self, trigger_reason: str, new_default_id: Optional[str] = None):
        """
        Evaluates audio state changes against safety rules:
        - Scenario A: Earphones were active/default, now disconnected, new output selected -> MUTE.
        - Scenario B: User manually switched default device while earphones remain connected -> DO NOT MUTE.
        - Reconnect: Earphones reconnect and become default again -> optionally restore previous state.
        """
        with self._cv:
            if not self.tracked_earphone_id:
                self.tracked_earphone_id, self.tracked_earphone_name = self.discover_tracked_earphone()

            # If Windows passed new_default_id directly in callback, use it; otherwise query
            if new_default_id:
                cur_def_id = new_default_id
                cur_def_name = get_friendly_name(self.enumerator, cur_def_id)
            else:
                cur_def_id, cur_def_name = get_default_render_device(self.enumerator)

            if not cur_def_id:
                return

            earphone_active = False
            if self.tracked_earphone_id:
                earphone_active = is_device_active(self.enumerator, self.tracked_earphone_id)

            # ----------------------------------------------------------------------
            # CASE 1: EARPHONES DISCONNECTED (Scenario A)
            # ----------------------------------------------------------------------
            if self.was_earphone_active_or_default and not earphone_active:
                # If earphones disconnected but Windows hasn't finished switching the default endpoint yet
                # (or cur_def_id is None during device teardown), micro-wait up to 200ms (10 x 20ms)
                # to catch the newly assigned speaker endpoint immediately.
                if not cur_def_id or cur_def_id == self.tracked_earphone_id:
                    for _ in range(10):
                        self._cv.wait(timeout=0.02)
                        new_id, new_name = get_default_render_device(self.enumerator)
                        if new_id and new_id != self.tracked_earphone_id:
                            cur_def_id, cur_def_name = new_id, new_name
                            break

                if not cur_def_id:
                    return

                if cur_def_id != self.tracked_earphone_id:
                    self.logger.warning(
                        "--> Wireless earphones disconnected! Windows switched default output to: '%s'",
                        cur_def_name
                    )

                    # Mute the newly selected default output device
                    if self.mute_new_default_only:
                        mute_endpoint(
                            self.enumerator,
                            cur_def_id,
                            cur_def_name,
                            self.saved_device_states,
                            self.logger,
                            safe_volume_cap=self.safe_volume_cap
                        )

                    # Optional broad mode: mute all non-earphone render endpoints
                    if self.mute_all_non_earphone:
                        try:
                            collection = self.enumerator.EnumAudioEndpoints(0, 1)  # eRender, ACTIVE
                            for idx in range(collection.GetCount()):
                                imm = collection.Item(idx)
                                dev_id = imm.GetId()
                                if dev_id != self.tracked_earphone_id and dev_id != cur_def_id:
                                    dev = AudioUtilities.CreateDevice(imm)
                                    mute_endpoint(
                                        self.enumerator,
                                        dev_id,
                                        dev.FriendlyName,
                                        self.saved_device_states,
                                        self.logger,
                                        safe_volume_cap=self.safe_volume_cap
                                    )
                        except Exception as e:
                            self.logger.error("Error executing broad mute: %s", e)

                    # Optional Desktop Toast Notification
                    if self.notify_on_disconnect:
                        show_desktop_notification(
                            "Windows Audio Auto-Mute",
                            f"Wireless earphones disconnected! Muted '{cur_def_name}' to protect privacy.",
                            self.logger
                        )

                    # Optional Media Pause
                    if self.pause_media:
                        trigger_media_pause(self.logger)

                    self.was_earphone_active_or_default = False
                    self.last_default_id = cur_def_id
                    self.last_default_name = cur_def_name

                    # Mark battery status as disconnected (preserving last known values)
                    self.battery_info.is_live = False
                    if self.battery_info.overall is not None or self.battery_info.left is not None or self.battery_info.right is not None or self.battery_info.case is not None:
                        self.logger.info("Earphones disconnected. Battery values marked as last known: %s", self.battery_info.summary_str())

                    self.logger.info("[STANDBY] Protection armed standby. Waiting for earphones to reconnect...")
                    return

            # ----------------------------------------------------------------------
            # CASE 2: MANUAL DEVICE SWITCH (Scenario B)
            # ----------------------------------------------------------------------
            if earphone_active and cur_def_id != self.tracked_earphone_id:
                if cur_def_id != self.last_default_id:
                    self.logger.info(
                        "Default playback device changed to '%s', but earphones ('%s') "
                        "are still connected. Treating as manual device switch (Scenario B); no mute applied.",
                        cur_def_name,
                        self.tracked_earphone_name
                    )
                    self.last_default_id = cur_def_id
                    self.last_default_name = cur_def_name
                    self.was_earphone_active_or_default = False
                    return

            # ----------------------------------------------------------------------
            # CASE 3: EARPHONES RECONNECTED
            # ----------------------------------------------------------------------
            if earphone_active and cur_def_id == self.tracked_earphone_id:
                if not self.was_earphone_active_or_default:
                    self.logger.info(
                        "Wireless earphones reconnected and active as default: '%s'",
                        self.tracked_earphone_name
                    )
                    self.was_earphone_active_or_default = True
                    self.logger.info("[ARMED] Earphones are active. Laptop speakers will be muted if disconnected.")

                    # Refresh battery immediately on reconnection
                    if self.battery_monitoring_enabled:
                        self.logger.info("Earphones connected. Refreshing battery status...")
                        self.refresh_battery(force=True)

                    # Optional restoration
                    if self.restore_on_reconnect and self.saved_device_states:
                        self.logger.info("Restoring previous audio states for muted devices...")
                        for dev_id in list(self.saved_device_states.keys()):
                            restore_endpoint(
                                self.enumerator,
                                dev_id,
                                self.saved_device_states,
                                self.logger
                            )

            # Update last known default
            self.last_default_id = cur_def_id
            self.last_default_name = cur_def_name

    def heartbeat_check(self):
        """
        Periodic fail-safe check run in the main thread loop.
        Re-acquires COM enumerator if invalid and refreshes battery at configured intervals.
        """
        with self._cv:
            # Proactively ping enumerator to detect RPC Server Unavailable (0x800706BA) after sleep/wake
            try:
                self.enumerator.GetDefaultAudioEndpoint(0, 0)
            except (comtypes.COMError, OSError) as e:
                hr = getattr(e, "hresult", 0)
                # 0x800706BA: RPC Server Unavailable, 0x80010108: RPC Disconnected, 0x80004005: E_FAIL
                if hr in (-2147023174, -2147417848, -2147467259):
                    self.logger.warning("Windows Audio COM service reconnected after system sleep/wake. Re-acquiring...")
                    try:
                        self.enumerator = AudioUtilities.GetDeviceEnumerator()
                        # Unregister old callback first to avoid RPC_E_CHANGED_MODE
                        if self._is_registered:
                            try:
                                self.enumerator.UnregisterEndpointNotificationCallback(self)
                            except Exception:
                                pass
                        self.enumerator.RegisterEndpointNotificationCallback(self)
                        self._is_registered = True
                        self.logger.info("Successfully re-registered audio event notifications after system wake.")
                    except Exception as re_err:
                        self.logger.debug("Re-registration note: %s", re_err)

            try:
                self._process_state_transition(trigger_reason="Heartbeat sync")
            except Exception as e:
                self.logger.debug("Heartbeat sync note: %s", e)

            # Battery monitoring interval check
            if self.battery_monitoring_enabled:
                import time
                now = time.monotonic()
                if now - self._last_battery_check_time >= self.battery_check_interval:
                    self.refresh_battery()