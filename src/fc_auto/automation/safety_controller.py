from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from fc_auto.domain.enums import StopReason
from fc_auto.domain.errors import SafetyControllerError


class SafetyState(StrEnum):
    READY = "READY"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    EMERGENCY_STOPPED = "EMERGENCY_STOPPED"
    FAILED = "FAILED"


EXECUTABLE_STATES = frozenset({SafetyState.READY, SafetyState.RUNNING})


@dataclass(frozen=True, slots=True)
class SafetySnapshot:
    state: SafetyState
    can_execute: bool
    stop_reason: StopReason | str | None
    retry_count: int
    max_retry: int | None
    last_error: str | None
    timestamp: datetime
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "can_execute": self.can_execute,
            "stop_reason": self._stop_reason_value(),
            "retry_count": self.retry_count,
            "max_retry": self.max_retry,
            "last_error": self.last_error,
            "timestamp": self.timestamp.isoformat(),
            "metadata": deepcopy(self.metadata),
        }

    def _stop_reason_value(self) -> str | None:
        if isinstance(self.stop_reason, StopReason):
            return self.stop_reason.value
        return self.stop_reason


@dataclass(slots=True)
class SafetyController:
    state: SafetyState = SafetyState.READY
    max_retry: int | None = None
    clock: Any = field(default_factory=lambda: lambda: datetime.now(timezone.utc))
    stop_reason: StopReason | str | None = None
    retry_count: int = 0
    last_error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.state = self._validate_state(self.state)
        if self.max_retry is not None and (
            not isinstance(self.max_retry, int)
            or isinstance(self.max_retry, bool)
            or self.max_retry < 1
        ):
            raise SafetyControllerError("SafetyController max_retry must be an integer >= 1.")
        if not isinstance(self.retry_count, int) or isinstance(self.retry_count, bool):
            raise SafetyControllerError("SafetyController retry_count must be an integer.")
        if self.retry_count < 0:
            raise SafetyControllerError("SafetyController retry_count cannot be negative.")
        self.metadata = deepcopy(self.metadata)

    def can_execute_action(self) -> bool:
        return self.state in EXECUTABLE_STATES and not self.has_retry_exceeded()

    def mark_running(self, *, metadata: dict[str, Any] | None = None) -> SafetySnapshot:
        if self.state in {SafetyState.EMERGENCY_STOPPED, SafetyState.FAILED}:
            raise SafetyControllerError(f"Cannot start from safety state {self.state.value}.")
        self.state = SafetyState.RUNNING
        self.stop_reason = None
        self._merge_metadata(metadata)
        return self.snapshot()

    def pause(self, *, metadata: dict[str, Any] | None = None) -> SafetySnapshot:
        if self.state not in EXECUTABLE_STATES:
            raise SafetyControllerError(f"Cannot pause from safety state {self.state.value}.")
        self.state = SafetyState.PAUSED
        self._merge_metadata(metadata)
        return self.snapshot()

    def resume(self, *, metadata: dict[str, Any] | None = None) -> SafetySnapshot:
        if self.state != SafetyState.PAUSED:
            raise SafetyControllerError(f"Cannot resume from safety state {self.state.value}.")
        self.state = SafetyState.RUNNING
        self.stop_reason = None
        self._merge_metadata(metadata)
        return self.snapshot()

    def stop(
        self,
        *,
        reason: StopReason | str = StopReason.USER_STOP,
        metadata: dict[str, Any] | None = None,
    ) -> SafetySnapshot:
        self.state = SafetyState.STOPPED
        self.stop_reason = self._validate_stop_reason(reason)
        self._merge_metadata(metadata)
        return self.snapshot()

    def emergency_stop(
        self,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> SafetySnapshot:
        self.state = SafetyState.EMERGENCY_STOPPED
        self.stop_reason = StopReason.EMERGENCY_STOP
        self._merge_metadata(metadata)
        return self.snapshot()

    def fail(
        self,
        error: BaseException | str,
        *,
        reason: StopReason | str = StopReason.CRITICAL_ERROR,
        metadata: dict[str, Any] | None = None,
    ) -> SafetySnapshot:
        self.state = SafetyState.FAILED
        self.stop_reason = self._validate_stop_reason(reason)
        self.last_error = str(error)
        self._merge_metadata(metadata)
        return self.snapshot()

    def reset(self, *, metadata: dict[str, Any] | None = None) -> SafetySnapshot:
        self.state = SafetyState.READY
        self.stop_reason = None
        self.retry_count = 0
        self.last_error = None
        self._merge_metadata(metadata)
        return self.snapshot()

    def record_retry(self, *, metadata: dict[str, Any] | None = None) -> SafetySnapshot:
        self.retry_count += 1
        self._merge_metadata(metadata)
        if self.has_retry_exceeded():
            self.state = SafetyState.STOPPED
            self.stop_reason = StopReason.MAX_RETRY_EXCEEDED
        return self.snapshot()

    def has_retry_exceeded(self) -> bool:
        return self.max_retry is not None and self.retry_count > self.max_retry

    def attach_hotkeys(
        self,
        hotkey_listener: Any,
        *,
        emergency_stop_hotkey: str | None = None,
        pause_hotkey: str | None = None,
        resume_hotkey: str | None = None,
        stop_hotkey: str | None = None,
    ) -> None:
        if emergency_stop_hotkey:
            hotkey_listener.register_hotkey(
                "emergency_stop",
                emergency_stop_hotkey,
                self.emergency_stop,
            )
        if pause_hotkey:
            hotkey_listener.register_hotkey("pause", pause_hotkey, self.pause)
        if resume_hotkey:
            hotkey_listener.register_hotkey("resume", resume_hotkey, self.resume)
        if stop_hotkey:
            hotkey_listener.register_hotkey("stop", stop_hotkey, self.stop)

    def snapshot(self) -> SafetySnapshot:
        return SafetySnapshot(
            state=self.state,
            can_execute=self.can_execute_action(),
            stop_reason=self.stop_reason,
            retry_count=self.retry_count,
            max_retry=self.max_retry,
            last_error=self.last_error,
            timestamp=self.clock(),
            metadata=self.metadata,
        )

    def _merge_metadata(self, metadata: dict[str, Any] | None) -> None:
        if metadata:
            self.metadata.update(deepcopy(metadata))

    def _validate_state(self, state: SafetyState | str) -> SafetyState:
        try:
            return state if isinstance(state, SafetyState) else SafetyState(str(state).strip().upper())
        except ValueError as exc:
            raise SafetyControllerError(f"Unknown safety state: {state}.") from exc

    def _validate_stop_reason(self, reason: StopReason | str) -> StopReason | str:
        if isinstance(reason, StopReason):
            return reason
        if not isinstance(reason, str) or not reason.strip():
            raise SafetyControllerError("Safety stop reason is required.")
        return reason.strip()
