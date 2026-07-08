from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Protocol

from fc_auto.domain.enums import ActionType, StopReason, WorkflowState
from fc_auto.domain.errors import WorkflowEngineError
from fc_auto.workflow.buy_workflow import BuyWorkflowMock, BuyWorkflowMockResult
from fc_auto.workflow.sell_workflow import SellWorkflowMock, SellWorkflowMockResult
from fc_auto.workflow.state_machine import WorkflowStateMachine
from fc_auto.workflow.stop_conditions import StopConditionEvaluator
from fc_auto.workflow.workflow_context import WorkflowContext


class MockWorkflowRunner(Protocol):
    def run(self) -> BuyWorkflowMockResult | SellWorkflowMockResult:
        ...


MockWorkflowFactory = Callable[..., MockWorkflowRunner]
MockWorkflowResult = BuyWorkflowMockResult | SellWorkflowMockResult


@dataclass(frozen=True, slots=True)
class WorkflowEngineResult:
    action_type: ActionType
    status: WorkflowState
    reason: StopReason | str | None
    attempts: int
    target_price: int | None
    last_price: int | None
    current_price: int | None
    success: bool
    events: list[str] = field(default_factory=list)
    state_history: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "action_type", self._validate_action_type(self.action_type))
        object.__setattr__(self, "status", self._validate_state(self.status))
        object.__setattr__(self, "events", list(self.events))
        object.__setattr__(self, "state_history", deepcopy(self.state_history))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @classmethod
    def from_mock_result(
        cls,
        *,
        action_type: ActionType,
        result: MockWorkflowResult,
        metadata: dict[str, Any] | None = None,
    ) -> WorkflowEngineResult:
        result_metadata = deepcopy(metadata or {})
        result_metadata.update(deepcopy(result.metadata))
        return cls(
            action_type=action_type,
            status=result.status,
            reason=result.reason,
            attempts=result.attempts,
            target_price=result.target_price,
            last_price=result.last_price,
            current_price=result.current_price,
            success=result.success,
            events=result.events,
            state_history=result.state_history,
            metadata=result_metadata,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_type": self.action_type.value,
            "status": self.status.value,
            "reason": self._reason_to_str(self.reason),
            "attempts": self.attempts,
            "target_price": self.target_price,
            "last_price": self.last_price,
            "current_price": self.current_price,
            "success": self.success,
            "events": list(self.events),
            "state_history": deepcopy(self.state_history),
            "metadata": deepcopy(self.metadata),
        }

    def _validate_action_type(self, value: ActionType | str) -> ActionType:
        try:
            return value if isinstance(value, ActionType) else ActionType(str(value).strip().upper())
        except ValueError as exc:
            raise WorkflowEngineError(f"Unsupported workflow action type: {value}.") from exc

    def _validate_state(self, value: WorkflowState | str) -> WorkflowState:
        try:
            return value if isinstance(value, WorkflowState) else WorkflowState(str(value).strip().upper())
        except ValueError as exc:
            raise WorkflowEngineError(f"Unsupported workflow status: {value}.") from exc

    def _reason_to_str(self, value: StopReason | str | None) -> str | None:
        if isinstance(value, StopReason):
            return value.value
        return value


@dataclass(slots=True)
class WorkflowEngine:
    buy_workflow_factory: MockWorkflowFactory = BuyWorkflowMock
    sell_workflow_factory: MockWorkflowFactory = SellWorkflowMock
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.metadata = deepcopy(self.metadata)

    def run(
        self,
        context: WorkflowContext,
        *,
        price_source: Any,
        submitter: Any,
        action_type: ActionType | str | None = None,
        stop_evaluator: StopConditionEvaluator | None = None,
        state_machine: WorkflowStateMachine | None = None,
        stop_context_provider: Callable[[WorkflowContext], Mapping[str, Any]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> WorkflowEngineResult:
        return self.run_mock_workflow(
            context,
            price_source=price_source,
            submitter=submitter,
            action_type=action_type,
            stop_evaluator=stop_evaluator,
            state_machine=state_machine,
            stop_context_provider=stop_context_provider,
            metadata=metadata,
        )

    def run_mock_workflow(
        self,
        context: WorkflowContext,
        *,
        price_source: Any,
        submitter: Any,
        action_type: ActionType | str | None = None,
        stop_evaluator: StopConditionEvaluator | None = None,
        state_machine: WorkflowStateMachine | None = None,
        stop_context_provider: Callable[[WorkflowContext], Mapping[str, Any]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> WorkflowEngineResult:
        resolved_action_type = self._resolve_action_type(action_type or context.action_type)
        workflow_metadata = self._merged_metadata(metadata)
        factory = self._factory_for(resolved_action_type)
        workflow_kwargs: dict[str, Any] = {
            "context": context,
            "price_source": price_source,
            "submitter": submitter,
            "metadata": workflow_metadata,
        }
        if stop_evaluator is not None:
            workflow_kwargs["stop_evaluator"] = stop_evaluator
        if state_machine is not None:
            workflow_kwargs["state_machine"] = state_machine
        if stop_context_provider is not None:
            workflow_kwargs["stop_context_provider"] = stop_context_provider

        try:
            workflow = factory(**workflow_kwargs)
            result = workflow.run()
        except WorkflowEngineError:
            raise
        except Exception as exc:
            raise WorkflowEngineError(
                f"Mock {resolved_action_type.value} workflow could not be executed: {exc}"
            ) from exc

        if not isinstance(result, (BuyWorkflowMockResult, SellWorkflowMockResult)):
            raise WorkflowEngineError("Mock workflow returned an unsupported result type.")

        return WorkflowEngineResult.from_mock_result(
            action_type=resolved_action_type,
            result=result,
            metadata=workflow_metadata,
        )

    def _resolve_action_type(self, value: ActionType | str) -> ActionType:
        try:
            return value if isinstance(value, ActionType) else ActionType(str(value).strip().upper())
        except ValueError as exc:
            raise WorkflowEngineError(f"Unsupported workflow action type: {value}.") from exc

    def _factory_for(self, action_type: ActionType) -> MockWorkflowFactory:
        if action_type == ActionType.BUY:
            return self.buy_workflow_factory
        if action_type == ActionType.SELL:
            return self.sell_workflow_factory
        raise WorkflowEngineError(f"Unsupported workflow action type: {action_type}.")

    def _merged_metadata(self, metadata: dict[str, Any] | None) -> dict[str, Any]:
        merged = deepcopy(self.metadata)
        if metadata:
            merged.update(deepcopy(metadata))
        return merged
