from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from fc_auto.domain.errors import SafetyPolicyError


class SafetyMode(StrEnum):
    MOCK_DRY_RUN = "MOCK_DRY_RUN"
    PRODUCTION = "PRODUCTION"


class SafetyDecisionCode(StrEnum):
    ALLOWED = "ALLOWED"
    ACTION_TYPE_MISSING = "ACTION_TYPE_MISSING"
    ACTION_TYPE_UNKNOWN = "ACTION_TYPE_UNKNOWN"
    PRODUCTION_MODE_DISABLED = "PRODUCTION_MODE_DISABLED"
    FOCUS_NOT_CONFIRMED = "FOCUS_NOT_CONFIRMED"
    REGION_MISSING = "REGION_MISSING"
    REGION_INVALID = "REGION_INVALID"
    POINT_MISSING = "POINT_MISSING"
    POINT_OUTSIDE_REGION = "POINT_OUTSIDE_REGION"
    SAFETY_STATE_BLOCKED = "SAFETY_STATE_BLOCKED"
    WORKFLOW_STATE_BLOCKED = "WORKFLOW_STATE_BLOCKED"
    INPUT_INCOMPLETE = "INPUT_INCOMPLETE"


DEFAULT_ALLOWED_ACTION_TYPES = ("click",)


@dataclass(frozen=True, slots=True)
class SafetyDecision:
    allowed: bool
    reason_code: str
    message: str
    action_type: str | None = None
    region_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @classmethod
    def allow(
        cls,
        *,
        action_type: str,
        region_id: str | None = None,
        message: str = "Action is allowed by safety policy.",
        metadata: dict[str, Any] | None = None,
    ) -> SafetyDecision:
        return cls(
            allowed=True,
            reason_code=SafetyDecisionCode.ALLOWED.value,
            message=message,
            action_type=action_type,
            region_id=region_id,
            metadata=metadata or {},
        )

    @classmethod
    def block(
        cls,
        *,
        reason_code: SafetyDecisionCode | str,
        message: str,
        action_type: str | None = None,
        region_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SafetyDecision:
        code = reason_code.value if isinstance(reason_code, SafetyDecisionCode) else reason_code
        return cls(
            allowed=False,
            reason_code=code,
            message=message,
            action_type=action_type,
            region_id=region_id,
            metadata=metadata or {},
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "reason_code": self.reason_code,
            "message": self.message,
            "action_type": self.action_type,
            "region_id": self.region_id,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class SafetyPolicy:
    mode: SafetyMode | str = SafetyMode.MOCK_DRY_RUN
    allowed_action_types: tuple[str, ...] = DEFAULT_ALLOWED_ACTION_TYPES
    production_enabled: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        mode = self._validate_mode(self.mode)
        allowed_actions = self._normalize_allowed_actions(self.allowed_action_types)
        object.__setattr__(self, "mode", mode)
        object.__setattr__(self, "allowed_action_types", allowed_actions)
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def evaluate_action(
        self,
        action_type: str | None,
        *,
        region_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SafetyDecision:
        if not isinstance(action_type, str) or not action_type.strip():
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.ACTION_TYPE_MISSING,
                message="Action type is required.",
                region_id=region_id,
                metadata=metadata,
            )

        normalized_action = action_type.strip().lower()
        if normalized_action not in self.allowed_action_types:
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.ACTION_TYPE_UNKNOWN,
                message=f"Action type {normalized_action!r} is not allowed by this policy.",
                action_type=normalized_action,
                region_id=region_id,
                metadata=metadata,
            )

        if self.mode == SafetyMode.PRODUCTION and not self.production_enabled:
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.PRODUCTION_MODE_DISABLED,
                message="Production action mode is configured conservatively and is disabled.",
                action_type=normalized_action,
                region_id=region_id,
                metadata=metadata,
            )

        return SafetyDecision.allow(
            action_type=normalized_action,
            region_id=region_id,
            message="Action type is allowed in the active safety mode.",
            metadata=metadata,
        )

    def is_action_type_allowed(self, action_type: str | None) -> bool:
        return self.evaluate_action(action_type).allowed

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode.value,
            "allowed_action_types": list(self.allowed_action_types),
            "production_enabled": self.production_enabled,
            "metadata": deepcopy(self.metadata),
        }

    def _validate_mode(self, mode: SafetyMode | str) -> SafetyMode:
        try:
            if isinstance(mode, SafetyMode):
                return mode
            return SafetyMode(str(mode).strip().upper())
        except ValueError as exc:
            raise SafetyPolicyError(f"Unknown safety mode: {mode}.") from exc

    def _normalize_allowed_actions(self, action_types: tuple[str, ...]) -> tuple[str, ...]:
        normalized: list[str] = []
        for action_type in action_types:
            if not isinstance(action_type, str) or not action_type.strip():
                raise SafetyPolicyError("Allowed action types must be non-empty strings.")
            normalized.append(action_type.strip().lower())
        return tuple(dict.fromkeys(normalized))
