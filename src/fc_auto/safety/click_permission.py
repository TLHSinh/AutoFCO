from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from fc_auto.safety.focus_guard import FocusGuard
from fc_auto.safety.region_guard import RegionGuard
from fc_auto.safety.safety_policy import (
    SafetyDecision,
    SafetyDecisionCode,
    SafetyPolicy,
)


BLOCKED_SAFETY_STATES = frozenset(
    {"PAUSED", "STOPPED", "EMERGENCY_STOPPED", "FAILED"}
)
EXECUTABLE_SAFETY_STATES = frozenset({"READY", "RUNNING"})
EXECUTABLE_WORKFLOW_STATES = frozenset(
    {
        "RUNNING",
        "PREPARE_TARGET_PLAYER",
        "OPEN_ACTION_WINDOW",
        "READ_BASE_PRICE",
        "MONITOR_PRICE",
        "PRICE_NOT_CHANGED",
        "PRICE_CHANGED",
        "SUBMIT_ORDER",
        "VERIFY_SUCCESS",
        "SELECTING_PLAYER",
        "OPENING_INITIAL_BUY_WINDOW",
        "CLOSING_INITIAL_BUY_WINDOW",
        "OPENING_BUY_WINDOW",
        "NO_RESET",
        "CLOSING_BUY_WINDOW",
        "SELECTING_NEW_MAX_PRICE",
        "SUBMITTING_BUY_ONCE",
        "REOPENING_BUY_FOR_VERIFICATION",
        "TIMEOUT_OR_ROW_RELOAD_RECOVERY",
        "OPENING_INITIAL_SELL_WINDOW",
        "OPENING_SELL_WINDOW",
        "CLOSING_SELL_WINDOW",
        "SELECTING_NEW_MIN_PRICE",
        "SUBMITTING_SELL_ONCE",
        "REOPENING_SELL_FOR_VERIFICATION",
    }
)


@dataclass(frozen=True, slots=True)
class ClickActionRequest:
    action_type: str | None
    region_id: str | None
    x: int | None
    y: int | None
    workflow_state: str | None
    safety_state: str | None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_type": self.action_type,
            "region_id": self.region_id,
            "x": self.x,
            "y": self.y,
            "workflow_state": self.workflow_state,
            "safety_state": self.safety_state,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class ClickPermission:
    safety_policy: SafetyPolicy
    focus_guard: FocusGuard
    region_guard: RegionGuard
    require_running_workflow: bool = True

    def evaluate(self, request: ClickActionRequest | None) -> SafetyDecision:
        if request is None:
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.INPUT_INCOMPLETE,
                message="Click action request is required.",
            )

        action_type = self._normalize_optional(request.action_type)
        region_id = self._normalize_optional(request.region_id)
        metadata = request.to_dict()

        if action_type is None or region_id is None or request.x is None or request.y is None:
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.INPUT_INCOMPLETE,
                message="Action type, region ID, and point coordinates are required.",
                action_type=action_type,
                region_id=region_id,
                metadata=metadata,
            )

        policy_decision = self.safety_policy.evaluate_action(
            action_type,
            region_id=region_id,
            metadata=metadata,
        )
        if not policy_decision.allowed:
            return policy_decision

        safety_state_decision = self._evaluate_safety_state(
            request.safety_state,
            action_type=action_type,
            region_id=region_id,
            metadata=metadata,
        )
        if not safety_state_decision.allowed:
            return safety_state_decision

        workflow_state_decision = self._evaluate_workflow_state(
            request.workflow_state,
            action_type=action_type,
            region_id=region_id,
            metadata=metadata,
        )
        if not workflow_state_decision.allowed:
            return workflow_state_decision

        focus_result = self.focus_guard.check_focus(metadata=metadata)
        if not focus_result.focused:
            return focus_result.to_decision(action_type=action_type, region_id=region_id)

        region_decision = self.region_guard.check_point(
            region_id,
            request.x,
            request.y,
            action_type=action_type,
            metadata=metadata,
        )
        if not region_decision.allowed:
            return region_decision

        return SafetyDecision.allow(
            action_type=action_type,
            region_id=region_id,
            message="Click action passed focus, safety, workflow, policy, and region guards.",
            metadata=metadata,
        )

    def _evaluate_safety_state(
        self,
        safety_state: str | None,
        *,
        action_type: str,
        region_id: str,
        metadata: dict[str, Any],
    ) -> SafetyDecision:
        clean_state = self._normalize_optional(safety_state)
        if clean_state is None:
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.SAFETY_STATE_BLOCKED,
                message="Safety state is required.",
                action_type=action_type,
                region_id=region_id,
                metadata=metadata,
            )
        upper_state = clean_state.upper()
        if upper_state in BLOCKED_SAFETY_STATES:
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.SAFETY_STATE_BLOCKED,
                message=f"Safety state {upper_state} blocks click actions.",
                action_type=action_type,
                region_id=region_id,
                metadata=metadata,
            )
        if upper_state not in EXECUTABLE_SAFETY_STATES:
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.SAFETY_STATE_BLOCKED,
                message=f"Safety state {upper_state} is not executable.",
                action_type=action_type,
                region_id=region_id,
                metadata=metadata,
            )
        return SafetyDecision.allow(
            action_type=action_type,
            region_id=region_id,
            message="Safety state permits click evaluation.",
            metadata=metadata,
        )

    def _evaluate_workflow_state(
        self,
        workflow_state: str | None,
        *,
        action_type: str,
        region_id: str,
        metadata: dict[str, Any],
    ) -> SafetyDecision:
        if not self.require_running_workflow:
            return SafetyDecision.allow(
                action_type=action_type,
                region_id=region_id,
                message="Workflow state guard is disabled.",
                metadata=metadata,
            )
        clean_state = self._normalize_optional(workflow_state)
        if clean_state is None:
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.WORKFLOW_STATE_BLOCKED,
                message="Workflow state is required.",
                action_type=action_type,
                region_id=region_id,
                metadata=metadata,
            )
        upper_state = clean_state.upper()
        if upper_state not in EXECUTABLE_WORKFLOW_STATES:
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.WORKFLOW_STATE_BLOCKED,
                message=f"Workflow state {upper_state} does not allow click actions.",
                action_type=action_type,
                region_id=region_id,
                metadata=metadata,
            )
        return SafetyDecision.allow(
            action_type=action_type,
            region_id=region_id,
            message="Workflow state permits click evaluation.",
            metadata=metadata,
        )

    def _normalize_optional(self, value: str | None) -> str | None:
        if not isinstance(value, str):
            return None
        clean_value = value.strip()
        return clean_value or None
