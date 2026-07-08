from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from fc_auto.domain.enums import StopReason
from fc_auto.domain.errors import StopConditionError


@dataclass(frozen=True, slots=True)
class StopConditionResult:
    should_stop: bool
    reason: StopReason | None = None
    message: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.should_stop and self.reason is None:
            raise StopConditionError("A stopping result must include a stop reason.")
        if not self.should_stop and self.reason is not None:
            raise StopConditionError("A non-stopping result cannot include a stop reason.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))
        if self.message is not None:
            cleaned_message = str(self.message).strip()
            object.__setattr__(self, "message", cleaned_message or None)

    @classmethod
    def continue_running(cls, *, metadata: dict[str, Any] | None = None) -> StopConditionResult:
        return cls(should_stop=False, metadata=metadata or {})

    @classmethod
    def stop(
        cls,
        reason: StopReason,
        *,
        message: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> StopConditionResult:
        return cls(
            should_stop=True,
            reason=reason,
            message=message,
            metadata=metadata or {},
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "should_stop": self.should_stop,
            "reason": self.reason.value if self.reason is not None else None,
            "message": self.message,
            "metadata": deepcopy(self.metadata),
        }


class StopConditionEvaluator:
    def __init__(
        self,
        *,
        clock: Callable[[], datetime] | None = None,
        stop_on_empty_max_retry: bool = False,
    ) -> None:
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._stop_on_empty_max_retry = stop_on_empty_max_retry

    def evaluate(
        self,
        context: Any,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> StopConditionResult:
        result_metadata = deepcopy(metadata or {})
        matched = self._first_matching_condition(context)
        if matched is None:
            return StopConditionResult.continue_running(metadata=result_metadata)
        reason, message = matched
        return StopConditionResult.stop(reason, message=message, metadata=result_metadata)

    def _first_matching_condition(self, context: Any) -> tuple[StopReason, str] | None:
        checks = (
            self._emergency_stop_requested,
            self._user_stop_requested,
            self._critical_error,
            self._unknown_ui_state,
            self._ocr_failure,
            self._reset_window_ended,
            self._max_retry_reached,
            self._timeout,
            self._success,
        )
        for check in checks:
            result = check(context)
            if result is not None:
                return result
        return None

    def _success(self, context: Any) -> tuple[StopReason, str] | None:
        if self._read_bool(context, "success"):
            return StopReason.SUCCESS, "Workflow reported success."
        return None

    def _reset_window_ended(self, context: Any) -> tuple[StopReason, str] | None:
        if self._read_bool(context, "reset_window_ended"):
            return StopReason.RESET_WINDOW_ENDED, "Reset window ended."
        active_window_end = self._read(context, "active_window_end")
        if isinstance(active_window_end, datetime) and self._clock() > active_window_end:
            return StopReason.RESET_WINDOW_ENDED, "Active reset window ended."
        return None

    def _user_stop_requested(self, context: Any) -> tuple[StopReason, str] | None:
        if self._read_any_bool(context, ("user_stop", "user_stop_requested", "stop_requested")):
            return StopReason.USER_STOP, "User stop was requested."
        return None

    def _emergency_stop_requested(self, context: Any) -> tuple[StopReason, str] | None:
        if self._read_any_bool(context, ("emergency_stop", "emergency_stop_requested")):
            return StopReason.EMERGENCY_STOP, "Emergency stop was requested."
        return None

    def _max_retry_reached(self, context: Any) -> tuple[StopReason, str] | None:
        retry_count = self._read_int(context, "retry_count")
        max_retry = self._read_int(context, "max_retry")
        if retry_count is None or max_retry is None:
            return None
        if max_retry <= 0 and not self._stop_on_empty_max_retry:
            return None
        if retry_count >= max_retry:
            return StopReason.MAX_RETRY_EXCEEDED, "Maximum retry count reached."
        return None

    def _ocr_failure(self, context: Any) -> tuple[StopReason, str] | None:
        if self._read_any_bool(context, ("ocr_failure", "ocr_failed")):
            return StopReason.OCR_FAILURE, "OCR failure was reported."
        failure_count = self._read_int(context, "ocr_failure_count")
        threshold = self._read_int(context, "max_ocr_failures")
        if threshold is None:
            threshold = self._read_int(context, "ocr_failure_threshold")
        if failure_count is not None and threshold is not None and threshold > 0:
            if failure_count >= threshold:
                return StopReason.OCR_FAILURE, "OCR failure threshold reached."
        return None

    def _unknown_ui_state(self, context: Any) -> tuple[StopReason, str] | None:
        if self._read_any_bool(context, ("unknown_ui_state", "ui_state_unknown")):
            return StopReason.UI_STATE_UNKNOWN, "Unknown UI state was reported."
        return None

    def _critical_error(self, context: Any) -> tuple[StopReason, str] | None:
        if self._read_bool(context, "critical_error"):
            return StopReason.CRITICAL_ERROR, "Critical error was reported."
        return None

    def _timeout(self, context: Any) -> tuple[StopReason, str] | None:
        if self._read_any_bool(context, ("timeout", "timed_out")):
            return StopReason.TIMEOUT, "Timeout was reached."
        timeout_at = self._read(context, "timeout_at")
        if isinstance(timeout_at, datetime) and self._clock() >= timeout_at:
            return StopReason.TIMEOUT, "Timeout deadline was reached."
        return None

    def _read_any_bool(self, context: Any, names: tuple[str, ...]) -> bool:
        return any(self._read_bool(context, name) for name in names)

    def _read_bool(self, context: Any, name: str) -> bool:
        return self._read(context, name) is True

    def _read_int(self, context: Any, name: str) -> int | None:
        value = self._read(context, name)
        if isinstance(value, bool) or value is None:
            return None
        return value if isinstance(value, int) else None

    def _read(self, context: Any, name: str) -> Any:
        if isinstance(context, dict):
            return context.get(name)
        return getattr(context, name, None)


def evaluate_stop_conditions(
    context: Any,
    *,
    metadata: dict[str, Any] | None = None,
    clock: Callable[[], datetime] | None = None,
) -> StopConditionResult:
    return StopConditionEvaluator(clock=clock).evaluate(context, metadata=metadata)
