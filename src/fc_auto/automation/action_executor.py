from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from time import sleep
from typing import Any

from fc_auto.automation.keyboard_controller import KeyboardController
from fc_auto.automation.mouse_controller import MouseController
from fc_auto.automation.safety_controller import SafetyController
from fc_auto.domain.errors import (
    ActionExecutorError,
    KeyboardControllerError,
    MouseControllerError,
    SafetyControllerError,
)
from fc_auto.safety.click_permission import ClickActionRequest, ClickPermission
from fc_auto.safety.safety_policy import SafetyDecision, SafetyDecisionCode, SafetyPolicy


@dataclass(frozen=True, slots=True)
class ActionResult:
    action: str
    success: bool
    blocked: bool
    dry_run: bool | None
    timestamp: datetime
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "success": self.success,
            "blocked": self.blocked,
            "dry_run": self.dry_run,
            "timestamp": self.timestamp.isoformat(),
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class ActionExecutor:
    mouse_controller: MouseController
    keyboard_controller: KeyboardController
    safety_controller: SafetyController
    sleeper: Callable[[float], None] = sleep
    clock: Any = field(default_factory=lambda: lambda: datetime.now(timezone.utc))
    click_permission: ClickPermission | None = None
    safety_policy: SafetyPolicy | None = None
    require_safety_decisions: bool = False

    def move_to(
        self,
        x: int,
        y: int,
        *,
        metadata: dict[str, Any] | None = None,
        action_type: str = "move_to",
    ) -> ActionResult:
        clean_metadata = self._copy_metadata(metadata)
        safety_decisions = self._ensure_can_execute(
            "move_to",
            action_type=action_type,
            metadata=clean_metadata,
        )
        try:
            controller_result = self.mouse_controller.move_to(x, y, metadata=clean_metadata)
        except MouseControllerError as exc:
            raise ActionExecutorError(f"Mouse action move_to failed: {exc}") from exc
        return self._from_controller_result(
            "move_to",
            controller_result,
            clean_metadata,
            safety_decisions=safety_decisions,
        )

    def click(
        self,
        x: int,
        y: int,
        *,
        button: str = "left",
        metadata: dict[str, Any] | None = None,
        region_id: str | None = None,
        workflow_state: str | None = None,
        action_type: str = "click",
    ) -> ActionResult:
        clean_metadata = self._copy_metadata(metadata)
        safety_decisions = self._ensure_can_execute(
            "click",
            action_type=action_type,
            metadata=clean_metadata,
            region_id=region_id,
            x=x,
            y=y,
            workflow_state=workflow_state,
            click_like=True,
        )
        try:
            controller_result = self.mouse_controller.click(
                x,
                y,
                button=button,
                metadata=clean_metadata,
            )
        except MouseControllerError as exc:
            raise ActionExecutorError(f"Mouse action click failed: {exc}") from exc
        return self._from_controller_result(
            "click",
            controller_result,
            clean_metadata,
            safety_decisions=safety_decisions,
        )

    def press(
        self,
        key: str,
        *,
        metadata: dict[str, Any] | None = None,
        action_type: str = "press",
    ) -> ActionResult:
        clean_metadata = self._copy_metadata(metadata)
        safety_decisions = self._ensure_can_execute(
            "press",
            action_type=action_type,
            metadata=clean_metadata,
        )
        try:
            controller_result = self.keyboard_controller.press(key, metadata=clean_metadata)
        except KeyboardControllerError as exc:
            raise ActionExecutorError(f"Keyboard action press failed: {exc}") from exc
        return self._from_controller_result(
            "press",
            controller_result,
            clean_metadata,
            safety_decisions=safety_decisions,
        )

    def hotkey(
        self,
        *keys: str,
        metadata: dict[str, Any] | None = None,
        action_type: str = "hotkey",
    ) -> ActionResult:
        clean_metadata = self._copy_metadata(metadata)
        safety_decisions = self._ensure_can_execute(
            "hotkey",
            action_type=action_type,
            metadata=clean_metadata,
        )
        try:
            controller_result = self.keyboard_controller.hotkey(*keys, metadata=clean_metadata)
        except KeyboardControllerError as exc:
            raise ActionExecutorError(f"Keyboard action hotkey failed: {exc}") from exc
        return self._from_controller_result(
            "hotkey",
            controller_result,
            clean_metadata,
            safety_decisions=safety_decisions,
        )

    def type_text(
        self,
        text: str,
        *,
        metadata: dict[str, Any] | None = None,
        action_type: str = "type_text",
    ) -> ActionResult:
        clean_metadata = self._copy_metadata(metadata)
        safety_decisions = self._ensure_can_execute(
            "type_text",
            action_type=action_type,
            metadata=clean_metadata,
        )
        try:
            controller_result = self.keyboard_controller.type_text(text, metadata=clean_metadata)
        except KeyboardControllerError as exc:
            raise ActionExecutorError(f"Keyboard action type_text failed: {exc}") from exc
        return self._from_controller_result(
            "type_text",
            controller_result,
            clean_metadata,
            safety_decisions=safety_decisions,
        )

    def delay(
        self,
        seconds: float,
        *,
        metadata: dict[str, Any] | None = None,
        action_type: str = "delay",
    ) -> ActionResult:
        clean_metadata = self._copy_metadata(metadata)
        safety_decisions = self._ensure_can_execute(
            "delay",
            action_type=action_type,
            metadata=clean_metadata,
        )
        clean_seconds = self._validate_delay(seconds)
        try:
            self.sleeper(clean_seconds)
        except Exception as exc:
            raise ActionExecutorError(f"Delay action failed: {exc}") from exc

        result_metadata = deepcopy(clean_metadata)
        result_metadata["seconds"] = clean_seconds
        self._add_safety_decisions(result_metadata, safety_decisions)
        return ActionResult(
            action="delay",
            success=True,
            blocked=False,
            dry_run=None,
            timestamp=self.clock(),
            metadata=result_metadata,
        )

    def _ensure_can_execute(
        self,
        action: str,
        *,
        action_type: str,
        metadata: dict[str, Any],
        region_id: str | None = None,
        x: int | None = None,
        y: int | None = None,
        workflow_state: str | None = None,
        click_like: bool = False,
    ) -> list[SafetyDecision]:
        decisions: list[SafetyDecision] = []
        try:
            allowed = self.safety_controller.can_execute_action()
        except SafetyControllerError as exc:
            raise ActionExecutorError(f"Safety check failed for {action}: {exc}") from exc
        if not allowed:
            decision = self._safety_controller_block_decision(action_type, metadata, region_id)
            self._raise_blocked(action, decision, metadata)
        decisions.append(
            SafetyDecision.allow(
                action_type=action_type,
                region_id=region_id,
                message="SafetyController allows action execution.",
                metadata=metadata,
            )
        )

        if click_like:
            click_decision = self._evaluate_click_permission(
                action_type=action_type,
                region_id=region_id,
                x=x,
                y=y,
                workflow_state=workflow_state,
                metadata=metadata,
            )
            if not click_decision.allowed:
                self._raise_blocked(action, click_decision, metadata, decisions)
            decisions.append(click_decision)
            return decisions

        policy_decision = self._evaluate_policy(action_type, region_id=region_id, metadata=metadata)
        if policy_decision is not None:
            if not policy_decision.allowed:
                self._raise_blocked(action, policy_decision, metadata, decisions)
            decisions.append(policy_decision)
        return decisions

    def _from_controller_result(
        self,
        action: str,
        controller_result: Any,
        metadata: dict[str, Any],
        *,
        safety_decisions: list[SafetyDecision] | None = None,
    ) -> ActionResult:
        dry_run = getattr(controller_result, "dry_run", None)
        result_metadata = deepcopy(metadata)
        if hasattr(controller_result, "to_dict"):
            result_metadata["controller_result"] = controller_result.to_dict()
        self._add_safety_decisions(result_metadata, safety_decisions or [])
        return ActionResult(
            action=action,
            success=True,
            blocked=False,
            dry_run=dry_run,
            timestamp=self.clock(),
            metadata=result_metadata,
        )

    def _copy_metadata(self, metadata: dict[str, Any] | None) -> dict[str, Any]:
        return deepcopy(metadata) if metadata is not None else {}

    def _evaluate_click_permission(
        self,
        *,
        action_type: str,
        region_id: str | None,
        x: int | None,
        y: int | None,
        workflow_state: str | None,
        metadata: dict[str, Any],
    ) -> SafetyDecision:
        if self.click_permission is None:
            if self.require_safety_decisions:
                return SafetyDecision.block(
                    reason_code=SafetyDecisionCode.INPUT_INCOMPLETE,
                    message="ClickPermission is required but is not configured.",
                    action_type=action_type,
                    region_id=region_id,
                    metadata=metadata,
                )
            return SafetyDecision.allow(
                action_type=action_type,
                region_id=region_id,
                message="No ClickPermission configured; legacy dry-run guard path applies.",
                metadata=metadata,
            )
        request = ClickActionRequest(
            action_type=action_type,
            region_id=region_id,
            x=x,
            y=y,
            workflow_state=workflow_state,
            safety_state=getattr(self.safety_controller.state, "value", str(self.safety_controller.state)),
            metadata=metadata,
        )
        return self.click_permission.evaluate(request)

    def _evaluate_policy(
        self,
        action_type: str,
        *,
        region_id: str | None,
        metadata: dict[str, Any],
    ) -> SafetyDecision | None:
        if self.safety_policy is None:
            if self.require_safety_decisions:
                return SafetyDecision.block(
                    reason_code=SafetyDecisionCode.INPUT_INCOMPLETE,
                    message="SafetyPolicy is required but is not configured.",
                    action_type=action_type,
                    region_id=region_id,
                    metadata=metadata,
                )
            return None
        return self.safety_policy.evaluate_action(
            action_type,
            region_id=region_id,
            metadata=metadata,
        )

    def _safety_controller_block_decision(
        self,
        action_type: str,
        metadata: dict[str, Any],
        region_id: str | None,
    ) -> SafetyDecision:
        snapshot = self.safety_controller.snapshot()
        decision_metadata = deepcopy(metadata)
        decision_metadata["safety_controller"] = snapshot.to_dict()
        return SafetyDecision.block(
            reason_code=SafetyDecisionCode.SAFETY_STATE_BLOCKED,
            message=f"Action {action_type} blocked by safety controller.",
            action_type=action_type,
            region_id=region_id,
            metadata=decision_metadata,
        )

    def _raise_blocked(
        self,
        action: str,
        decision: SafetyDecision,
        metadata: dict[str, Any],
        prior_decisions: list[SafetyDecision] | None = None,
    ) -> None:
        result_metadata = deepcopy(metadata)
        self._add_safety_decisions(result_metadata, [*(prior_decisions or []), decision])
        result = ActionResult(
            action=action,
            success=False,
            blocked=True,
            dry_run=None,
            timestamp=self.clock(),
            metadata=result_metadata,
        )
        raise ActionExecutorError(
            f"Action {action} blocked by safety decision: {decision.reason_code}.",
            action_result=result,
        )

    def _add_safety_decisions(
        self,
        metadata: dict[str, Any],
        decisions: list[SafetyDecision],
    ) -> None:
        if decisions:
            metadata["safety_decisions"] = [decision.to_dict() for decision in decisions]

    def _validate_delay(self, seconds: float) -> float:
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
            raise ActionExecutorError("Delay seconds must be a number.")
        if seconds < 0:
            raise ActionExecutorError("Delay seconds cannot be negative.")
        return float(seconds)
