from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from fc_auto.domain.enums import ActionType, LogLevel, SpeedMode, StopReason, WorkflowState
from fc_auto.domain.errors import ConfigValidationError
from fc_auto.domain.value_objects import Region


@dataclass(frozen=True, slots=True)
class PlayerProfile:
    name: str
    position: int
    action_type: ActionType
    quantity: int
    reset_start: str
    reset_end: str
    retry_interval_ms: int
    max_retry: int
    speed_mode: SpeedMode
    stop_when_success: bool = True
    profile_id: int | None = None
    regions: tuple[Region, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.name:
            raise ConfigValidationError("Profile name is required.")
        if self.position < 1:
            raise ConfigValidationError("Player position must be greater than or equal to 1.")
        if self.quantity < 1:
            raise ConfigValidationError("Quantity must be greater than or equal to 1.")
        if self.retry_interval_ms < 0:
            raise ConfigValidationError("Retry interval must be greater than or equal to 0.")
        if self.max_retry < 1:
            raise ConfigValidationError("Max retry must be greater than or equal to 1.")


@dataclass(frozen=True, slots=True)
class PriceSnapshot:
    raw_text: str
    normalized_text: str
    numeric_value: int
    confidence: float
    region_name: str
    timestamp: datetime
    screenshot_path: str | None = None

    def __post_init__(self) -> None:
        if self.numeric_value < 0:
            raise ConfigValidationError("Price value must be non-negative.")
        if not 0 <= self.confidence <= 1:
            raise ConfigValidationError("OCR confidence must be between 0 and 1.")
        if not self.region_name:
            raise ConfigValidationError("OCR region name is required.")


@dataclass(slots=True)
class WorkflowRun:
    profile_id: int | None
    action_type: ActionType
    status: WorkflowState
    started_at: datetime
    workflow_run_id: int | None = None
    ended_at: datetime | None = None
    stop_reason: StopReason | None = None
    last_price: int | None = None
    current_price: int | None = None
    target_price: int | None = None
    retry_count: int = 0
    error_message: str | None = None

    def __post_init__(self) -> None:
        if self.retry_count < 0:
            raise ConfigValidationError("Retry count must be non-negative.")


@dataclass(frozen=True, slots=True)
class WorkflowEvent:
    workflow_run_id: int
    event_type: str
    level: LogLevel
    message: str
    created_at: datetime
    state: WorkflowState | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.workflow_run_id < 1:
            raise ConfigValidationError("Workflow event requires a saved workflow run ID.")
        if not self.event_type:
            raise ConfigValidationError("Workflow event type is required.")
        if not self.message:
            raise ConfigValidationError("Workflow event message is required.")
