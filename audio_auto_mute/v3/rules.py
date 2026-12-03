"""
v3 Scheduled Rules / Focus Modes - Time and context-based mute rules.
Phase 4 implementation with callbacks and rule execution.
"""
from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from datetime import time as dt_time
from enum import Enum
from pathlib import Path
from typing import Any

from .i18n import _

logger = logging.getLogger(__name__)


class TriggerType(Enum):
    """Rule trigger types."""
    SCHEDULE = "schedule"
    FOCUS_ASSIST = "focus_assist"
    PROCESS = "process"
    POWER = "power"


class FocusAssistState(Enum):
    """Windows Focus Assist states."""
    OFF = "off"
    PRIORITY_ONLY = "priority_only"
    ALARMS_ONLY = "alarms_only"


class PowerState(Enum):
    """Power states."""
    AC = "ac"
    BATTERY = "battery"
    BATTERY_SAVER = "battery_saver"


@dataclass
class ScheduleTrigger:
    """Schedule trigger configuration."""
    days: list[int]  # 0=Monday, 6=Sunday
    start_time: str  # HH:MM
    end_time: str    # HH:MM
    timezone: str = "local"


@dataclass
class FocusAssistTrigger:
    """Focus Assist trigger configuration."""
    states: list[str]  # FocusAssistState values


@dataclass
class ProcessTrigger:
    """Process trigger configuration."""
    process_names: list[str]  # e.g., ["Teams.exe", "zoom.exe"]


@dataclass
class PowerTrigger:
    """Power trigger configuration."""
    states: list[str]  # PowerState values


@dataclass
class RuleAction:
    """Rule action configuration."""
    mute_speakers: bool = True
    pause_media: bool = False
    notify: bool = False


@dataclass
class RuleConditions:
    """Rule conditions."""
    earphones_connected: bool | None = None  # None = don't care


@dataclass
class Rule:
    """Rule data model."""
    id: str
    name: str
    enabled: bool
    trigger_type: str
    trigger_config: dict[str, Any]
    action: dict[str, Any]
    conditions: dict[str, Any]
    priority: int = 0
    created: str = ""
    last_triggered: str = ""


class RulesManager:
    """
    Manages scheduled rules and focus modes with callback support.
    
    Features:
    - Rule persistence to JSON in %APPDATA%
    - Rule evaluation against context (time, focus assist, processes, power)
    - Rule execution (mute, pause media, notify)
    - Callbacks for rule triggers
    - Priority-based rule ordering
    """

    def __init__(self) -> None:
        self._rules_file = self._get_rules_file()
        self._rules: dict[str, Rule] = {}
        self._callbacks: list[Callable[[Rule, dict[str, Any]], None]] = []
        self._load_rules()
        self._executor: RuleExecutor | None = None

    # ── Internal helpers ──

    def _get_rules_file(self) -> Path:
        """Get rules file path."""
        import os
        appdata = os.getenv("APPDATA", "")
        if not appdata:
            appdata = str(Path.home() / "AppData" / "Roaming")
        rules_dir = Path(appdata) / "AudioAutoMute"
        rules_dir.mkdir(parents=True, exist_ok=True)
        return rules_dir / "rules.json"

    def _utc_now(self) -> str:
        """Get current UTC timestamp."""
        return datetime.now(timezone.utc).isoformat()

    def _load_rules(self) -> None:
        """Load rules from disk."""
        self._rules.clear()
        if self._rules_file.exists():
            try:
                with open(self._rules_file, encoding="utf-8") as f:
                    data = json.load(f)
                for rule_data in data.get("rules", []):
                    rule = Rule(**rule_data)
                    self._rules[rule.id] = rule
            except Exception as e:
                logger.warning("Failed to load rules: %s", e)

    def _save_rules(self) -> None:
        """Save rules to disk."""
        try:
            data = {
                "version": 1,
                "rules": [asdict(rule) for rule in self._rules.values()],
            }
            with open(self._rules_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error("Failed to save rules: %s", e)

    def _notify_callbacks(self, rule: Rule, context: dict[str, Any]) -> None:
        """Notify all registered callbacks of rule trigger."""
        for callback in self._callbacks:
            try:
                callback(rule, context)
            except Exception as e:
                logger.error("Rule callback error: %s", e)

    # ── Executor ──

    def set_executor(self, executor: RuleExecutor) -> None:
        """Set the rule executor for executing rule actions."""
        self._executor = executor

    def execute_rule(self, rule: Rule, context: dict[str, Any]) -> None:
        """Execute a rule's actions."""
        if not self._executor:
            logger.warning("No rule executor set, cannot execute rule: %s", rule.name)
            return

        action = rule.action
        if action.get("mute_speakers"):
            self._executor.mute_speakers(rule.name, context)
        if action.get("pause_media"):
            self._executor.pause_media(rule.name, context)
        if action.get("notify"):
            self._executor.notify(rule.name, context)

    # ── Public API ──

    def add_callback(self, callback: Callable[[Rule, dict[str, Any]], None]) -> None:
        """Register a callback for rule triggers."""
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def remove_callback(self, callback: Callable[[Rule, dict[str, Any]], None]) -> None:
        """Unregister a callback."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def get_rules(self) -> list[Rule]:
        """Get all rules sorted by priority."""
        return sorted(self._rules.values(), key=lambda r: -r.priority)

    def get_rule(self, rule_id: str) -> Rule | None:
        """Get rule by ID."""
        return self._rules.get(rule_id)

    def create_rule(self, name: str, trigger_type: TriggerType,
                    trigger_config: dict[str, Any],
                    action: RuleAction | None = None,
                    conditions: RuleConditions | None = None) -> Rule:
        """Create a new rule."""
        rule = Rule(
            id=str(uuid.uuid4()),
            name=name,
            enabled=True,
            trigger_type=trigger_type.value,
            trigger_config=trigger_config,
            action=asdict(action) if action else asdict(RuleAction()),
            conditions=asdict(conditions) if conditions else asdict(RuleConditions()),
            priority=len(self._rules),
            created=self._utc_now(),
        )
        self._rules[rule.id] = rule
        self._save_rules()
        logger.info("Created rule: %s (%s)", name, trigger_type.value)
        return rule

    def update_rule(self, rule_id: str, **kwargs) -> Rule | None:
        """Update rule fields."""
        if rule_id not in self._rules:
            return None

        rule = self._rules[rule_id]
        for key, value in kwargs.items():
            if hasattr(rule, key):
                setattr(rule, key, value)

        self._save_rules()
        logger.info("Updated rule: %s", rule_id)
        return rule

    def delete_rule(self, rule_id: str) -> bool:
        """Delete a rule."""
        if rule_id not in self._rules:
            return False

        del self._rules[rule_id]
        self._save_rules()
        logger.info("Deleted rule: %s", rule_id)
        return True

    def set_rule_enabled(self, rule_id: str, enabled: bool) -> bool:
        """Enable/disable a rule."""
        return self.update_rule(rule_id, enabled=enabled) is not None

    def reorder_rules(self, rule_ids: list[str]) -> None:
        """Reorder rules by priority."""
        for i, rule_id in enumerate(rule_ids):
            if rule_id in self._rules:
                self._rules[rule_id].priority = len(rule_ids) - i
        self._save_rules()

    def evaluate_rules(self, context: dict[str, Any]) -> list[Rule]:
        """
        Evaluate all enabled rules against current context.
        Returns list of matching rules and executes them.
        """
        matches = []
        for rule in self.get_rules():
            if not rule.enabled:
                continue

            if self._match_rule(rule, context):
                matches.append(rule)
                rule.last_triggered = self._utc_now()
                self._notify_callbacks(rule, context)
                self.execute_rule(rule, context)

        if matches:
            self._save_rules()

        return matches

    def _match_rule(self, rule: Rule, context: dict[str, Any]) -> bool:
        """Check if rule matches current context."""
        trigger_type = rule.trigger_type
        config = rule.trigger_config
        conditions = rule.conditions

        # Check conditions first
        if conditions.get("earphones_connected") is not None:
            if context.get("earphones_connected") != conditions["earphones_connected"]:
                return False

        if trigger_type == TriggerType.SCHEDULE.value:
            return self._match_schedule(config, context)
        elif trigger_type == TriggerType.FOCUS_ASSIST.value:
            return self._match_focus_assist(config, context)
        elif trigger_type == TriggerType.PROCESS.value:
            return self._match_process(config, context)
        elif trigger_type == TriggerType.POWER.value:
            return self._match_power(config, context)

        return False

    def _match_schedule(self, config: dict[str, Any], context: dict[str, Any]) -> bool:
        """Match schedule trigger."""
        now = datetime.now()
        weekday = now.weekday()  # 0=Monday

        if weekday not in config.get("days", []):
            return False

        start_str = config.get("start_time", "00:00")
        end_str = config.get("end_time", "23:59")

        try:
            start = dt_time.fromisoformat(start_str)
            end = dt_time.fromisoformat(end_str)
        except ValueError:
            return False

        current = now.time()

        if start <= end:
            return start <= current <= end
        else:  # Overnight schedule
            return current >= start or current <= end

    def _match_focus_assist(self, config: dict[str, Any], context: dict[str, Any]) -> bool:
        """Match Focus Assist trigger."""
        current_state = context.get("focus_assist_state", FocusAssistState.OFF.value)
        return current_state in config.get("states", [])

    def _match_process(self, config: dict[str, Any], context: dict[str, Any]) -> bool:
        """Match process trigger."""
        running_processes = context.get("running_processes", [])
        for process_name in config.get("process_names", []):
            if any(process_name.lower() in p.lower() for p in running_processes):
                return True
        return False

    def _match_power(self, config: dict[str, Any], context: dict[str, Any]) -> bool:
        """Match power trigger."""
        current_state = context.get("power_state", PowerState.AC.value)
        return current_state in config.get("states", [])


class RuleExecutor:
    """
    Executes rule actions (mute, pause media, notify).
    Integrates with the audio monitor and notifications system.
    """

    def __init__(self, monitor: Any, logger: logging.Logger | None = None) -> None:
        self._monitor = monitor
        self._logger = logger or logging.getLogger("AudioAutoMute.Rules")

    def mute_speakers(self, rule_name: str, context: dict[str, Any]) -> None:
        """Mute speakers as per rule action."""
        self._logger.info("Rule '%s': Muting speakers", rule_name)
        if self._monitor:
            # Mute the default output device
            from ..audio.devices import get_default_render_device
            from ..audio.mute import mute_endpoint

            def_id, def_name = get_default_render_device(self._monitor.enumerator)
            if def_id:
                mute_endpoint(
                    self._monitor.enumerator,
                    def_id,
                    def_name or "Unknown",
                    self._monitor.saved_device_states,
                    self._logger,
                    safe_volume_cap=self._monitor.safe_volume_cap,
                )
                self._monitor.was_earphone_active_or_default = False
                self._logger.info("Rule '%s': Speakers muted (%s)", rule_name, def_name)

    def pause_media(self, rule_name: str, context: dict[str, Any]) -> None:
        """Pause media as per rule action."""
        self._logger.info("Rule '%s': Pausing media", rule_name)
        from ..notifications import trigger_media_pause
        trigger_media_pause(self._logger)

    def notify(self, rule_name: str, context: dict[str, Any]) -> None:
        """Show notification as per rule action."""
        self._logger.info("Rule '%s': Showing notification", rule_name)
        from ..notifications import show_desktop_notification
        show_desktop_notification(
            _("Audio Rule: {name}").format(name=rule_name),
            _("Rule triggered and executed"),
            self._logger,
        )


# Global instances
_rules_manager: RulesManager | None = None


def get_rules_manager() -> RulesManager:
    """Get global RulesManager instance."""
    global _rules_manager
    if _rules_manager is None:
        _rules_manager = RulesManager()
    return _rules_manager
