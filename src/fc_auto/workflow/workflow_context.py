from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from fc_auto.domain.enums import ActionType, SpeedMode, StopReason, WorkflowState
from fc_auto.domain.errors import WorkflowContextError


@dataclass(slots=True)
class WorkflowContext:
    action_type: ActionType | str
    player_row: int
    workflow_run_id: int | None = None
    profile_id: int | None = None
    profile_name: str | None = None
    quantity: int | None = None
    reset_start_expression: str | None = None
    reset_end_expression: str | None = None
    active_window_start: datetime | None = None
    active_window_end: datetime | None = None
    retry_interval_ms: int | None = None
    max_retry: int | None = None
    retry_count: int = 0
    state: WorkflowState | str = WorkflowState.IDLE
    last_price: int | None = None
    current_price: int | None = None
    target_price: int | None = None
    target_rank: int | None = None
    target_rank_max: int | None = None
    stop_when_success: bool = True
    speed_mode: SpeedMode | str | None = None
    stop_reason: StopReason | str | None = None
    success: bool = False
    last_error: str | None = None
    started_at: datetime | None = None
    updated_at: datetime | None = None
    ended_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    clock: Callable[[], datetime] = field(
        default_factory=lambda: lambda: datetime.now(timezone.utc),
        repr=False,
        compare=False,
    )

    def __post_init__(self) -> None:
        self.action_type = self._validate_action_type(self.action_type)
        self.player_row = self._validate_positive_int("player_row", self.player_row)
        self.workflow_run_id = self._validate_optional_positive_int(
            "workflow_run_id",
            self.workflow_run_id,
        )
        self.profile_id = self._validate_optional_positive_int("profile_id", self.profile_id)
        self.quantity = self._validate_optional_positive_int("quantity", self.quantity)
        self.retry_count = self._validate_non_negative_int("retry_count", self.retry_count)
        self.max_retry = self._validate_optional_positive_int("max_retry", self.max_retry)
        self.retry_interval_ms = self._validate_optional_non_negative_int(
            "retry_interval_ms",
            self.retry_interval_ms,
        )
        self.state = self._validate_state(self.state)
        self.speed_mode = self._validate_optional_speed_mode(self.speed_mode)
        self.stop_reason = self._validate_optional_stop_reason(self.stop_reason)
        self.last_price = self._validate_optional_price("last_price", self.last_price)
        self.current_price = self._validate_optional_price("current_price", self.current_price)
        self.target_price = self._validate_optional_price("target_price", self.target_price)
        self.target_rank = self._validate_optional_positive_int("target_rank", self.target_rank)
        self.target_rank_max = self._validate_optional_positive_int(
            "target_rank_max",
            self.target_rank_max,
        )
        if (
            self.target_rank is not None
            and self.target_rank_max is not None
            and self.target_rank > self.target_rank_max
        ):
            raise WorkflowContextError("target_rank cannot be greater than target_rank_max.")
        now = self.clock()
        if self.started_at is None:
            self.started_at = now
        if self.updated_at is None:
            self.updated_at = self.started_at
        self.metadata = deepcopy(self.metadata)

    def update_price(
        self,
        *,
        current_price: int,
        last_price: int | None = None,
        target_price: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if last_price is not None:
            self.last_price = self._validate_optional_price("last_price", last_price)
        elif self.current_price is not None:
            self.last_price = self.current_price
        self.current_price = self._validate_optional_price("current_price", current_price)
        if target_price is not None:
            self.target_price = self._validate_optional_price("target_price", target_price)
        self._touch(metadata)

    def increment_retry(self, *, metadata: dict[str, Any] | None = None) -> int:
        self.retry_count += 1
        self._touch(metadata)
        return self.retry_count

    def has_retry_exceeded(self) -> bool:
        return self.max_retry is not None and self.retry_count > self.max_retry

    def mark_success(
        self,
        *,
        reason: StopReason | str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.success = True
        self.state = WorkflowState.SUCCESS
        self.stop_reason = self._validate_optional_stop_reason(reason) or self._success_reason()
        self.ended_at = self.ended_at or self.clock()
        self._touch(metadata)

    def mark_stopped(
        self,
        reason: StopReason | str,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.success = False
        self.state = WorkflowState.STOPPED
        self.stop_reason = self._validate_optional_stop_reason(reason)
        self.ended_at = self.ended_at or self.clock()
        self._touch(metadata)

    def mark_failed(
        self,
        error: BaseException | str,
        *,
        reason: StopReason | str = StopReason.CRITICAL_ERROR,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.success = False
        self.state = WorkflowState.FAILED
        self.stop_reason = self._validate_optional_stop_reason(reason)
        self.last_error = str(error)
        self.ended_at = self.ended_at or self.clock()
        self._touch(metadata)

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_run_id": self.workflow_run_id,
            "profile_id": self.profile_id,
            "profile_name": self.profile_name,
            "action_type": self.action_type.value,
            "player_row": self.player_row,
            "quantity": self.quantity,
            "reset_start_expression": self.reset_start_expression,
            "reset_end_expression": self.reset_end_expression,
            "active_window_start": self._datetime_to_str(self.active_window_start),
            "active_window_end": self._datetime_to_str(self.active_window_end),
            "retry_interval_ms": self.retry_interval_ms,
            "max_retry": self.max_retry,
            "retry_count": self.retry_count,
            "state": self.state.value,
            "last_price": self.last_price,
            "current_price": self.current_price,
            "target_price": self.target_price,
            "target_rank": self.target_rank,
            "target_rank_max": self.target_rank_max,
            "stop_when_success": self.stop_when_success,
            "speed_mode": self.speed_mode.value if self.speed_mode is not None else None,
            "stop_reason": self._stop_reason_to_str(self.stop_reason),
            "success": self.success,
            "last_error": self.last_error,
            "started_at": self.started_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "ended_at": self._datetime_to_str(self.ended_at),
            "metadata": deepcopy(self.metadata),
        }

    def _touch(self, metadata: dict[str, Any] | None = None) -> None:
        if metadata:
            self.metadata.update(deepcopy(metadata))
        self.updated_at = self.clock()

    def _success_reason(self) -> StopReason:
        return StopReason.BUY_SUCCESS if self.action_type == ActionType.BUY else StopReason.SELL_SUCCESS

    def _validate_action_type(self, value: ActionType | str) -> ActionType:
        try:
            return value if isinstance(value, ActionType) else ActionType(str(value).strip().upper())
        except ValueError as exc:
            raise WorkflowContextError(f"Invalid workflow action type: {value}.") from exc

    def _validate_state(self, value: WorkflowState | str) -> WorkflowState:
        try:
            return value if isinstance(value, WorkflowState) else WorkflowState(str(value).strip().upper())
        except ValueError as exc:
            raise WorkflowContextError(f"Invalid workflow state: {value}.") from exc

    def _validate_optional_speed_mode(self, value: SpeedMode | str | None) -> SpeedMode | None:
        if value is None:
            return None
        try:
            return value if isinstance(value, SpeedMode) else SpeedMode(str(value).strip().upper())
        except ValueError as exc:
            raise WorkflowContextError(f"Invalid speed mode: {value}.") from exc

    def _validate_optional_stop_reason(self, value: StopReason | str | None) -> StopReason | str | None:
        if value is None:
            return None
        if isinstance(value, StopReason):
            return value
        if not isinstance(value, str) or not value.strip():
            raise WorkflowContextError("Workflow stop reason must be a non-empty string.")
        normalized = value.strip().upper()
        try:
            return StopReason(normalized)
        except ValueError:
            return value.strip()

    def _validate_positive_int(self, field_name: str, value: int) -> int:
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise WorkflowContextError(f"{field_name} must be an integer greater than or equal to 1.")
        return value

    def _validate_optional_positive_int(self, field_name: str, value: int | None) -> int | None:
        if value is None:
            return None
        return self._validate_positive_int(field_name, value)

    def _validate_non_negative_int(self, field_name: str, value: int) -> int:
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise WorkflowContextError(f"{field_name} must be a non-negative integer.")
        return value

    def _validate_optional_non_negative_int(self, field_name: str, value: int | None) -> int | None:
        if value is None:
            return None
        return self._validate_non_negative_int(field_name, value)

    def _validate_optional_price(self, field_name: str, value: int | None) -> int | None:
        if value is None:
            return None
        return self._validate_non_negative_int(field_name, value)

    def _datetime_to_str(self, value: datetime | None) -> str | None:
        return value.isoformat() if value is not None else None

    def _stop_reason_to_str(self, value: StopReason | str | None) -> str | None:
        if isinstance(value, StopReason):
            return value.value
        return value
