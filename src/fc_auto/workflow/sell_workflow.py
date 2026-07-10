from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Protocol

from fc_auto.domain.enums import ActionType, StopReason, WorkflowState
from fc_auto.domain.errors import SellWorkflowMockError
from fc_auto.workflow.state_machine import WorkflowStateMachine
from fc_auto.workflow.stop_conditions import StopConditionEvaluator, StopConditionResult
from fc_auto.workflow.workflow_context import WorkflowContext


SELL_OFFICIAL_TRACE_LABELS = (
    "manual_favorite_page_precondition",
    "select_configured_favorite_row",
    "open_sell_window_via_R05",
    "read_LastMinPrice_from_S02",
    "read_CurrentMinPrice_from_S02",
    "compare_CurrentMinPrice_to_LastMinPrice",
    "cancel_S06_and_reopen_R05_when_unchanged",
    "select_new_MinPrice_when_changed",
    "verify_PriceInput_equals_CurrentMinPrice",
    "confirm_sell_order_via_S05",
    "verify_sell_order_table_first_row_S08",
    "success_when_price_equals_CurrentMinPrice_and_quantity_less_than_3",
)


class MockMinPriceSource(Protocol):
    def read_base_min_price(self, context: WorkflowContext) -> int:
        ...

    def read_current_min_price(self, context: WorkflowContext) -> int:
        ...


class MockSellOrderSubmitter(Protocol):
    def submit_sell_order(self, context: WorkflowContext, price: int) -> bool:
        ...


@dataclass(frozen=True, slots=True)
class SellWorkflowMockResult:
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
        object.__setattr__(self, "status", self._validate_state(self.status))
        object.__setattr__(self, "events", list(self.events))
        object.__setattr__(self, "state_history", deepcopy(self.state_history))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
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

    def _validate_state(self, value: WorkflowState | str) -> WorkflowState:
        return value if isinstance(value, WorkflowState) else WorkflowState(str(value).strip().upper())

    def _reason_to_str(self, value: StopReason | str | None) -> str | None:
        if isinstance(value, StopReason):
            return value.value
        return value


@dataclass(slots=True)
class SellWorkflowMock:
    context: WorkflowContext
    price_source: MockMinPriceSource
    submitter: MockSellOrderSubmitter
    stop_evaluator: StopConditionEvaluator = field(default_factory=StopConditionEvaluator)
    state_machine: WorkflowStateMachine | None = None
    stop_context_provider: Callable[[WorkflowContext], Mapping[str, Any]] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.context.action_type != ActionType.SELL:
            raise SellWorkflowMockError("SellWorkflowMock requires a SELL workflow context.")
        if self.context.max_retry is None:
            raise SellWorkflowMockError("SellWorkflowMock requires context.max_retry to bound the mock loop.")
        self.state_machine = self.state_machine or WorkflowStateMachine(context=self.context)
        self.metadata = deepcopy(self.metadata)

    def run(self) -> SellWorkflowMockResult:
        events: list[str] = ["MANUAL_FAVORITE_PAGE_PRECONDITION"]
        try:
            stop_result = self._evaluate_stop()
            if stop_result.should_stop:
                return self._apply_stop(stop_result, events)

            self._transition(WorkflowState.WAITING_FOR_RESET_WINDOW, "mock workflow started")
            self._transition(WorkflowState.PREPARE_TARGET_PLAYER, "configured player row selected")
            events.append("PLAYER_ROW_SELECTED")

            self._transition(WorkflowState.OPEN_ACTION_WINDOW, "mock sell window opened")
            events.append("SELL_WINDOW_OPENED")

            self._transition(WorkflowState.READ_BASE_PRICE, "base min price requested")
            base_price = self._read_base_price()
            self.context.update_price(
                current_price=base_price,
                last_price=base_price,
                metadata={"LastMinPrice": base_price, "base_min_price": base_price},
            )
            events.append("BASE_MIN_PRICE_READ")
            events.append("LAST_MIN_PRICE_READ")

            self._transition(WorkflowState.MONITOR_PRICE, "monitoring current min price")
            return self._monitor_until_stop_or_success(events)
        except Exception as exc:
            return self._fail(exc, events)

    def _monitor_until_stop_or_success(self, events: list[str]) -> SellWorkflowMockResult:
        while True:
            stop_result = self._evaluate_stop()
            if stop_result.should_stop:
                return self._apply_stop(stop_result, events)

            current_price = self._read_current_price()
            self.context.update_price(
                current_price=current_price,
                metadata={"CurrentMinPrice": current_price, "current_min_price": current_price},
            )
            events.append("CURRENT_MIN_PRICE_READ")

            if current_price == self.context.last_price:
                self._transition(WorkflowState.PRICE_NOT_CHANGED, "min price unchanged")
                events.append("PRICE_UNCHANGED")
                self.context.increment_retry(metadata={"price_unchanged": True})

                stop_result = self._evaluate_stop()
                if stop_result.should_stop:
                    return self._apply_stop(stop_result, events)

                self._transition(WorkflowState.OPEN_ACTION_WINDOW, "mock cancel and reopen sell window")
                events.append("SELL_CANCEL_REOPEN_LOOP")
                events.append("SELL_WINDOW_REOPENED")
                self._transition(WorkflowState.MONITOR_PRICE, "continue monitoring current min price")
                continue

            self._transition(WorkflowState.PRICE_CHANGED, "min price changed")
            self.context.update_price(
                current_price=current_price,
                last_price=self.context.last_price,
                target_price=current_price,
                metadata={"target_price": current_price},
            )
            events.append("PRICE_CHANGED")
            events.append("NEW_MIN_PRICE_SELECTED")
            events.append("PRICE_INPUT_VERIFIED")

            self._transition(WorkflowState.SUBMIT_ORDER, "mock sell order submitted")
            if self.submitter.submit_sell_order(self.context, current_price) is not True:
                raise SellWorkflowMockError("Mock sell submitter returned failure.")
            events.append("SELL_ORDER_SUBMITTED")

            self._transition(WorkflowState.VERIFY_SUCCESS, "mock sell order success verified")
            events.append("SUCCESS_VERIFIED")
            events.append("SELL_ORDER_TABLE_FIRST_ROW_VERIFIED")
            events.append("SELL_SUCCESS_RULE_PRICE_EQ_CURRENT_MIN_PRICE_AND_QUANTITY_LT_3")

            self.context.mark_success(
                reason=StopReason.SELL_SUCCESS,
                metadata={
                    "target_price": current_price,
                    "verification_region_id": "S08",
                    "success_condition": "price == CurrentMinPrice and quantity < 3",
                },
            )
            self._transition(WorkflowState.SUCCESS, "mock sell workflow succeeded")
            events.append("WORKFLOW_SUCCEEDED")
            return self._result(
                status=WorkflowState.SUCCESS,
                reason=StopReason.SELL_SUCCESS,
                events=events,
                success=True,
            )

    def _read_base_price(self) -> int:
        return self._validate_price(
            "base min price",
            self.price_source.read_base_min_price(self.context),
        )

    def _read_current_price(self) -> int:
        return self._validate_price(
            "current min price",
            self.price_source.read_current_min_price(self.context),
        )

    def _validate_price(self, label: str, value: int) -> int:
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise SellWorkflowMockError(f"Mock {label} must be a non-negative integer.")
        return value

    def _evaluate_stop(self) -> StopConditionResult:
        return self.stop_evaluator.evaluate(self._stop_context())

    def _stop_context(self) -> dict[str, Any]:
        data = {
            "success": self.context.success,
            "active_window_end": self.context.active_window_end,
            "retry_count": self.context.retry_count,
            "max_retry": self.context.max_retry,
        }
        if self.stop_context_provider is not None:
            data.update(dict(self.stop_context_provider(self.context)))
        return data

    def _apply_stop(
        self,
        stop_result: StopConditionResult,
        events: list[str],
    ) -> SellWorkflowMockResult:
        reason = self._normalize_stop_reason(stop_result.reason)
        if reason == StopReason.SELL_SUCCESS:
            self.context.mark_success(reason=reason, metadata=stop_result.metadata)
            self._transition_if_allowed(WorkflowState.SUCCESS, "mock stop condition reported success")
            events.append("WORKFLOW_SUCCEEDED")
            return self._result(
                status=WorkflowState.SUCCESS,
                reason=reason,
                events=events,
                success=True,
                extra_metadata=stop_result.metadata,
            )
        if reason == StopReason.CRITICAL_ERROR:
            self.context.mark_failed(
                stop_result.message or "Critical stop condition reported.",
                reason=reason,
                metadata=stop_result.metadata,
            )
            self._transition_if_allowed(WorkflowState.FAILED, "mock stop condition reported failure")
            events.append("WORKFLOW_FAILED")
            return self._result(
                status=WorkflowState.FAILED,
                reason=reason,
                events=events,
                success=False,
                extra_metadata=stop_result.metadata,
            )
        self.context.mark_stopped(reason, metadata=stop_result.metadata)
        self._transition_if_allowed(WorkflowState.STOPPED, "mock stop condition reported stop")
        events.append("WORKFLOW_STOPPED")
        return self._result(
            status=WorkflowState.STOPPED,
            reason=reason,
            events=events,
            success=False,
            extra_metadata=stop_result.metadata,
        )

    def _fail(self, error: BaseException, events: list[str]) -> SellWorkflowMockResult:
        self.context.mark_failed(error, reason=StopReason.CRITICAL_ERROR)
        self._transition_if_allowed(WorkflowState.FAILED, "mock sell workflow failed")
        events.append("WORKFLOW_FAILED")
        return self._result(
            status=WorkflowState.FAILED,
            reason=StopReason.CRITICAL_ERROR,
            events=events,
            success=False,
            extra_metadata={"error": str(error)},
        )

    def _normalize_stop_reason(self, reason: StopReason | None) -> StopReason:
        if reason is None:
            raise SellWorkflowMockError("Stop condition result did not include a reason.")
        if reason == StopReason.SUCCESS:
            return StopReason.SELL_SUCCESS
        return reason

    def _transition(self, state: WorkflowState, reason: str) -> None:
        assert self.state_machine is not None
        self.state_machine.transition_to(state, reason=reason)

    def _transition_if_allowed(self, state: WorkflowState, reason: str) -> None:
        assert self.state_machine is not None
        if self.state_machine.current_state == state:
            return
        if self.state_machine.can_transition_to(state):
            self.state_machine.transition_to(state, reason=reason)

    def _result(
        self,
        *,
        status: WorkflowState,
        reason: StopReason | str | None,
        events: list[str],
        success: bool,
        extra_metadata: dict[str, Any] | None = None,
    ) -> SellWorkflowMockResult:
        assert self.state_machine is not None
        metadata = deepcopy(self.metadata)
        metadata.setdefault("official_workflow", self._official_workflow_metadata())
        if extra_metadata:
            metadata.update(deepcopy(extra_metadata))
        return SellWorkflowMockResult(
            status=status,
            reason=reason,
            attempts=self.context.retry_count,
            target_price=self.context.target_price,
            last_price=self.context.last_price,
            current_price=self.context.current_price,
            success=success,
            events=events,
            state_history=[transition.to_dict() for transition in self.state_machine.history],
            metadata=metadata,
        )

    def _official_workflow_metadata(self) -> dict[str, Any]:
        row_region_id = "R02" if self.context.player_row == 1 else "R03" if self.context.player_row == 2 else None
        return {
            "user_precondition": "favorite_page_already_open",
            "manual_start": True,
            "does_not_navigate_to_favorite_page": True,
            "does_not_search_players": True,
            "click_source": "semantic_region_center",
            "template_role": "evidence_only",
            "ocr_role": "future_price_data",
            "price_tracking": {
                "last_price_label": "LastMinPrice",
                "current_price_label": "CurrentMinPrice",
                "comparison": "CurrentMinPrice != LastMinPrice",
                "read_region_id": "S02",
            },
            "regions": {
                "favorite_row": row_region_id,
                "open_sell": "R05",
                "min_price_read": "S02",
                "price_input": "S03",
                "confirm_sell": "S05",
                "cancel_sell": "S06",
                "verify_order_table_first_row": "S08",
            },
            "unchanged_price_loop": {
                "condition": "CurrentMinPrice == LastMinPrice",
                "cancel_region_id": "S06",
                "reopen_region_id": "R05",
            },
            "success_verification": {
                "table_row": "first",
                "region_id": "S08",
                "condition": "price == CurrentMinPrice and quantity < 3",
            },
            "trace_labels": list(SELL_OFFICIAL_TRACE_LABELS),
        }
