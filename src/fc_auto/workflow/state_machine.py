from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from fc_auto.domain.enums import WorkflowState
from fc_auto.domain.errors import WorkflowStateMachineError


TERMINAL_STATES = frozenset(
    {
        WorkflowState.SUCCESS,
        WorkflowState.STOPPED,
        WorkflowState.FAILED,
    }
)

DEFAULT_ALLOWED_TRANSITIONS: Mapping[WorkflowState, frozenset[WorkflowState]] = {
    WorkflowState.IDLE: frozenset(
        {
            WorkflowState.WAITING_FOR_RESET_WINDOW,
            WorkflowState.STOPPED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.WAITING_FOR_RESET_WINDOW: frozenset(
        {
            WorkflowState.PREPARE_TARGET_PLAYER,
            WorkflowState.STOPPED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.PREPARE_TARGET_PLAYER: frozenset(
        {
            WorkflowState.OPEN_ACTION_WINDOW,
            WorkflowState.STOPPED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.OPEN_ACTION_WINDOW: frozenset(
        {
            WorkflowState.READ_BASE_PRICE,
            WorkflowState.MONITOR_PRICE,
            WorkflowState.STOPPED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.READ_BASE_PRICE: frozenset(
        {
            WorkflowState.MONITOR_PRICE,
            WorkflowState.STOPPED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.MONITOR_PRICE: frozenset(
        {
            WorkflowState.PRICE_NOT_CHANGED,
            WorkflowState.PRICE_CHANGED,
            WorkflowState.STOPPED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.PRICE_NOT_CHANGED: frozenset(
        {
            WorkflowState.OPEN_ACTION_WINDOW,
            WorkflowState.MONITOR_PRICE,
            WorkflowState.STOPPED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.PRICE_CHANGED: frozenset(
        {
            WorkflowState.SUBMIT_ORDER,
            WorkflowState.STOPPED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.SUBMIT_ORDER: frozenset(
        {
            WorkflowState.VERIFY_SUCCESS,
            WorkflowState.STOPPED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.VERIFY_SUCCESS: frozenset(
        {
            WorkflowState.SUCCESS,
            WorkflowState.MONITOR_PRICE,
            WorkflowState.STOPPED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.SUCCESS: frozenset(),
    WorkflowState.STOPPED: frozenset(),
    WorkflowState.FAILED: frozenset(),
}


@dataclass(frozen=True, slots=True)
class StateTransition:
    from_state: WorkflowState
    to_state: WorkflowState
    timestamp: datetime
    reason: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "from_state", self._validate_state(self.from_state))
        object.__setattr__(self, "to_state", self._validate_state(self.to_state))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))
        if self.reason is not None and not str(self.reason).strip():
            raise WorkflowStateMachineError("State transition reason cannot be blank.")
        if self.reason is not None:
            object.__setattr__(self, "reason", str(self.reason).strip())

    def to_dict(self) -> dict[str, Any]:
        return {
            "from_state": self.from_state.value,
            "to_state": self.to_state.value,
            "timestamp": self.timestamp.isoformat(),
            "reason": self.reason,
            "metadata": deepcopy(self.metadata),
        }

    def _validate_state(self, value: WorkflowState | str) -> WorkflowState:
        try:
            return value if isinstance(value, WorkflowState) else WorkflowState(str(value).strip().upper())
        except ValueError as exc:
            raise WorkflowStateMachineError(f"Unknown workflow state: {value}.") from exc


@dataclass(slots=True)
class WorkflowStateMachine:
    initial_state: WorkflowState | str = WorkflowState.IDLE
    current_state: WorkflowState | str | None = None
    context: Any = None
    allowed_transitions: Mapping[
        WorkflowState | str,
        Iterable[WorkflowState | str],
    ] | None = None
    clock: Callable[[], datetime] = field(
        default_factory=lambda: lambda: datetime.now(timezone.utc),
        repr=False,
        compare=False,
    )
    history: list[StateTransition] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.initial_state = self._validate_state(self.initial_state)
        context_state = getattr(self.context, "state", None)
        state = self.current_state if self.current_state is not None else context_state
        self.current_state = self._validate_state(state or self.initial_state)
        self.allowed_transitions = self._validate_allowed_transitions(
            self.allowed_transitions or DEFAULT_ALLOWED_TRANSITIONS
        )
        self.history = list(self.history)
        self._sync_context_state()

    def transition_to(
        self,
        next_state: WorkflowState | str,
        *,
        reason: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> StateTransition:
        clean_next_state = self._validate_state(next_state)
        if not self.can_transition_to(clean_next_state):
            raise WorkflowStateMachineError(
                f"Cannot transition from {self.current_state.value} to {clean_next_state.value}."
            )
        transition = StateTransition(
            from_state=self.current_state,
            to_state=clean_next_state,
            timestamp=self.clock(),
            reason=reason,
            metadata=metadata or {},
        )
        self.current_state = clean_next_state
        self.history.append(transition)
        self._sync_context_state()
        return transition

    def can_transition_to(self, next_state: WorkflowState | str) -> bool:
        clean_next_state = self._validate_state(next_state)
        if self.is_terminal():
            return False
        return clean_next_state in self.allowed_transitions.get(self.current_state, frozenset())

    def is_terminal(self, state: WorkflowState | str | None = None) -> bool:
        clean_state = self.current_state if state is None else self._validate_state(state)
        return clean_state in TERMINAL_STATES

    def reset(
        self,
        *,
        reason: str | None = "reset",
        metadata: dict[str, Any] | None = None,
    ) -> StateTransition | None:
        if self.current_state == self.initial_state:
            return None
        transition = StateTransition(
            from_state=self.current_state,
            to_state=self.initial_state,
            timestamp=self.clock(),
            reason=reason,
            metadata=metadata or {},
        )
        self.current_state = self.initial_state
        self.history.append(transition)
        self._sync_context_state()
        return transition

    def to_dict(self) -> dict[str, Any]:
        return {
            "initial_state": self.initial_state.value,
            "current_state": self.current_state.value,
            "is_terminal": self.is_terminal(),
            "allowed_next_states": [
                state.value for state in sorted(self.allowed_transitions[self.current_state])
            ],
            "history": [transition.to_dict() for transition in self.history],
        }

    def _sync_context_state(self) -> None:
        if self.context is not None:
            self.context.state = self.current_state

    def _validate_allowed_transitions(
        self,
        allowed_transitions: Mapping[WorkflowState | str, Iterable[WorkflowState | str]],
    ) -> dict[WorkflowState, frozenset[WorkflowState]]:
        validated: dict[WorkflowState, frozenset[WorkflowState]] = {}
        for from_state, next_states in allowed_transitions.items():
            clean_from_state = self._validate_state(from_state)
            validated[clean_from_state] = frozenset(
                self._validate_state(next_state) for next_state in next_states
            )
        for state in WorkflowState:
            validated.setdefault(state, frozenset())
        return validated

    def _validate_state(self, value: WorkflowState | str) -> WorkflowState:
        try:
            return value if isinstance(value, WorkflowState) else WorkflowState(str(value).strip().upper())
        except ValueError as exc:
            raise WorkflowStateMachineError(f"Unknown workflow state: {value}.") from exc
