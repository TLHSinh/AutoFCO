from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Protocol

from fc_auto.safety.safety_policy import SafetyDecision, SafetyDecisionCode


class FocusProvider(Protocol):
    def is_focused(self, expected_target: str | None = None) -> bool:
        """Return whether the expected target is focused."""


@dataclass(frozen=True, slots=True)
class FocusCheckResult:
    focused: bool
    reason_code: str
    message: str
    expected_target: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_decision(
        self,
        *,
        action_type: str | None = None,
        region_id: str | None = None,
    ) -> SafetyDecision:
        if self.focused:
            return SafetyDecision.allow(
                action_type=action_type or "focus_check",
                region_id=region_id,
                message=self.message,
                metadata=self.metadata,
            )
        return SafetyDecision.block(
            reason_code=self.reason_code,
            message=self.message,
            action_type=action_type,
            region_id=region_id,
            metadata=self.metadata,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "focused": self.focused,
            "reason_code": self.reason_code,
            "message": self.message,
            "expected_target": self.expected_target,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class FocusGuard:
    expected_target: str | None = None
    provider: FocusProvider | None = None
    require_focus: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.metadata = deepcopy(self.metadata)

    def check_focus(self, *, metadata: dict[str, Any] | None = None) -> FocusCheckResult:
        result_metadata = self._merged_metadata(metadata)
        if not self.require_focus:
            return FocusCheckResult(
                focused=True,
                reason_code=SafetyDecisionCode.ALLOWED.value,
                message="Focus guard is disabled for this policy.",
                expected_target=self.expected_target,
                metadata=result_metadata,
            )

        if self.provider is None:
            return FocusCheckResult(
                focused=False,
                reason_code=SafetyDecisionCode.FOCUS_NOT_CONFIRMED.value,
                message="Focus cannot be confirmed because no focus provider is configured.",
                expected_target=self.expected_target,
                metadata=result_metadata,
            )

        try:
            focused = bool(self.provider.is_focused(self.expected_target))
        except Exception as exc:
            result_metadata["provider_error"] = str(exc)
            return FocusCheckResult(
                focused=False,
                reason_code=SafetyDecisionCode.FOCUS_NOT_CONFIRMED.value,
                message="Focus provider failed; safety fails closed.",
                expected_target=self.expected_target,
                metadata=result_metadata,
            )

        if not focused:
            return FocusCheckResult(
                focused=False,
                reason_code=SafetyDecisionCode.FOCUS_NOT_CONFIRMED.value,
                message="Expected target focus is not confirmed.",
                expected_target=self.expected_target,
                metadata=result_metadata,
            )

        return FocusCheckResult(
            focused=True,
            reason_code=SafetyDecisionCode.ALLOWED.value,
            message="Expected target focus is confirmed.",
            expected_target=self.expected_target,
            metadata=result_metadata,
        )

    def is_focused(self) -> bool:
        return self.check_focus().focused

    def _merged_metadata(self, metadata: dict[str, Any] | None) -> dict[str, Any]:
        result = deepcopy(self.metadata)
        if metadata:
            result.update(deepcopy(metadata))
        return result
