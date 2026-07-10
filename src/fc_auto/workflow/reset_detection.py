from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from fc_auto.domain.errors import ResetDetectionError


@dataclass(frozen=True, slots=True)
class ResetDetectionResult:
    workflow_type: str
    last_price: int | None
    current_price: int | None
    reset_detected: bool
    unchanged: bool
    invalid_read: bool
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "workflow_type", _workflow_type(self.workflow_type))
        if self.last_price is not None and not _is_non_negative_int(self.last_price):
            raise ResetDetectionError("Last price must be a non-negative integer when provided.")
        if self.current_price is not None and not _is_non_negative_int(self.current_price):
            raise ResetDetectionError("Current price must be a non-negative integer when provided.")
        if sum(bool(value) for value in (self.reset_detected, self.unchanged, self.invalid_read)) != 1:
            raise ResetDetectionError("Exactly one reset detection status must be true.")
        if not isinstance(self.message, str) or not self.message.strip():
            raise ResetDetectionError("Reset detection message is required.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_type": self.workflow_type,
            "last_price": self.last_price,
            "current_price": self.current_price,
            "reset_detected": self.reset_detected,
            "unchanged": self.unchanged,
            "invalid_read": self.invalid_read,
            "message": self.message,
            "metadata": deepcopy(self.metadata),
        }


class ResetDetectionService:
    def detect(
        self,
        *,
        workflow_type: str,
        last_price: int | None,
        current_price: int | None,
        metadata: dict[str, Any] | None = None,
    ) -> ResetDetectionResult:
        clean_workflow = _workflow_type(workflow_type)
        if not _is_non_negative_int(last_price) or not _is_non_negative_int(current_price):
            return ResetDetectionResult(
                workflow_type=clean_workflow,
                last_price=last_price,
                current_price=current_price,
                reset_detected=False,
                unchanged=False,
                invalid_read=True,
                message="Reset detection requires parsed last and current prices.",
                metadata=metadata or {},
            )
        if current_price == last_price:
            return ResetDetectionResult(
                workflow_type=clean_workflow,
                last_price=last_price,
                current_price=current_price,
                reset_detected=False,
                unchanged=True,
                invalid_read=False,
                message="Price is unchanged; reset has not occurred.",
                metadata=metadata or {},
            )
        return ResetDetectionResult(
            workflow_type=clean_workflow,
            last_price=last_price,
            current_price=current_price,
            reset_detected=True,
            unchanged=False,
            invalid_read=False,
            message="Price changed; reset detected.",
            metadata=metadata or {},
        )


def _workflow_type(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ResetDetectionError("Workflow type is required.")
    clean = value.strip().upper()
    if clean not in {"BUY", "SELL"}:
        raise ResetDetectionError(f"Unsupported workflow type {clean!r}.")
    return clean


def _is_non_negative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0
