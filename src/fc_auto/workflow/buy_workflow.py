from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Protocol

from fc_auto.domain.enums import ActionType, StopReason, WorkflowState
from fc_auto.domain.errors import BuyWorkflowMockError
from fc_auto.workflow.state_machine import WorkflowStateMachine
from fc_auto.workflow.stop_conditions import StopConditionEvaluator, StopConditionResult
from fc_auto.workflow.workflow_context import WorkflowContext


BUY_OFFICIAL_TRACE_LABELS = (
    "manual_favorite_page_precondition",
    "select_configured_favorite_row",
    "open_buy_window_via_R04",
    "read_LastMaxPrice_from_B02",
    "read_CurrentMaxPrice_from_B02",
    "compare_CurrentMaxPrice_to_LastMaxPrice",
    "cancel_B06_and_reopen_R04_when_unchanged",
    "select_new_MaxPrice_when_changed",
    "verify_PriceInput_equals_CurrentMaxPrice",
    "confirm_buy_order_via_B05",
    "verify_buy_order_table_last_row_B08",
    "success_when_price_equals_CurrentMaxPrice_and_quantity_less_than_5",
)


class MockMaxPriceSource(Protocol):
    def read_base_max_price(self, context: WorkflowContext) -> int:
        ...

    def read_current_max_price(self, context: WorkflowContext) -> int:
        ...


class MockBuyOrderSubmitter(Protocol):
    def submit_buy_order(self, context: WorkflowContext, price: int) -> bool:
        ...


@dataclass(frozen=True, slots=True)
class BuyWorkflowMockResult:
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
class BuyWorkflowMock:
    context: WorkflowContext
    price_source: MockMaxPriceSource
    submitter: MockBuyOrderSubmitter
    stop_evaluator: StopConditionEvaluator = field(default_factory=StopConditionEvaluator)
    state_machine: WorkflowStateMachine | None = None
    stop_context_provider: Callable[[WorkflowContext], Mapping[str, Any]] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.context.action_type != ActionType.BUY:
            raise BuyWorkflowMockError("BuyWorkflowMock requires a BUY workflow context.")
        if self.context.max_retry is None:
            raise BuyWorkflowMockError("BuyWorkflowMock requires context.max_retry to bound the mock loop.")
        self.state_machine = self.state_machine or WorkflowStateMachine(context=self.context)
        self.metadata = deepcopy(self.metadata)

    def run(self) -> BuyWorkflowMockResult:
        events: list[str] = ["MANUAL_FAVORITE_PAGE_PRECONDITION"]
        try:
            stop_result = self._evaluate_stop()
            if stop_result.should_stop:
                return self._apply_stop(stop_result, events)

            self._transition(WorkflowState.WAITING_FOR_RESET_WINDOW, "mock workflow started")
            self._transition(WorkflowState.PREPARE_TARGET_PLAYER, "configured player row selected")
            events.append("PLAYER_ROW_SELECTED")

            self._transition(WorkflowState.OPEN_ACTION_WINDOW, "mock buy window opened")
            events.append("BUY_WINDOW_OPENED")

            self._transition(WorkflowState.READ_BASE_PRICE, "base max price requested")
            base_price = self._read_base_price()
            self.context.update_price(
                current_price=base_price,
                last_price=base_price,
                metadata={"LastMaxPrice": base_price, "base_max_price": base_price},
            )
            events.append("BASE_MAX_PRICE_READ")
            events.append("LAST_MAX_PRICE_READ")

            self._transition(WorkflowState.MONITOR_PRICE, "monitoring current max price")
            return self._monitor_until_stop_or_success(events)
        except Exception as exc:
            return self._fail(exc, events)

    def _monitor_until_stop_or_success(self, events: list[str]) -> BuyWorkflowMockResult:
        while True:
            stop_result = self._evaluate_stop()
            if stop_result.should_stop:
                return self._apply_stop(stop_result, events)

            current_price = self._read_current_price()
            self.context.update_price(
                current_price=current_price,
                metadata={"CurrentMaxPrice": current_price, "current_max_price": current_price},
            )
            events.append("CURRENT_MAX_PRICE_READ")

            if current_price == self.context.last_price:
                self._transition(WorkflowState.PRICE_NOT_CHANGED, "max price unchanged")
                events.append("PRICE_UNCHANGED")
                self.context.increment_retry(metadata={"price_unchanged": True})

                stop_result = self._evaluate_stop()
                if stop_result.should_stop:
                    return self._apply_stop(stop_result, events)

                self._transition(WorkflowState.OPEN_ACTION_WINDOW, "mock cancel and reopen buy window")
                events.append("BUY_CANCEL_REOPEN_LOOP")
                events.append("BUY_WINDOW_REOPENED")
                self._transition(WorkflowState.MONITOR_PRICE, "continue monitoring current max price")
                continue

            self._transition(WorkflowState.PRICE_CHANGED, "max price changed")
            self.context.update_price(
                current_price=current_price,
                last_price=self.context.last_price,
                target_price=current_price,
                metadata={"target_price": current_price},
            )
            events.append("PRICE_CHANGED")
            events.append("NEW_MAX_PRICE_SELECTED")
            events.append("PRICE_INPUT_VERIFIED")

            self._transition(WorkflowState.SUBMIT_ORDER, "mock buy order submitted")
            if self.submitter.submit_buy_order(self.context, current_price) is not True:
                raise BuyWorkflowMockError("Mock buy submitter returned failure.")
            events.append("BUY_ORDER_SUBMITTED")

            self._transition(WorkflowState.VERIFY_SUCCESS, "mock buy order success verified")
            events.append("SUCCESS_VERIFIED")
            events.append("BUY_ORDER_TABLE_LAST_ROW_VERIFIED")
            events.append("BUY_SUCCESS_RULE_PRICE_EQ_CURRENT_MAX_PRICE_AND_QUANTITY_LT_5")

            self.context.mark_success(
                reason=StopReason.BUY_SUCCESS,
                metadata={
                    "target_price": current_price,
                    "verification_region_id": "B08",
                    "success_condition": "price == CurrentMaxPrice and quantity < 5",
                },
            )
            self._transition(WorkflowState.SUCCESS, "mock buy workflow succeeded")
            events.append("WORKFLOW_SUCCEEDED")
            return self._result(
                status=WorkflowState.SUCCESS,
                reason=StopReason.BUY_SUCCESS,
                events=events,
                success=True,
            )

    def _read_base_price(self) -> int:
        return self._validate_price(
            "base max price",
            self.price_source.read_base_max_price(self.context),
        )

    def _read_current_price(self) -> int:
        return self._validate_price(
            "current max price",
            self.price_source.read_current_max_price(self.context),
        )

    def _validate_price(self, label: str, value: int) -> int:
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise BuyWorkflowMockError(f"Mock {label} must be a non-negative integer.")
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
    ) -> BuyWorkflowMockResult:
        reason = self._normalize_stop_reason(stop_result.reason)
        if reason == StopReason.BUY_SUCCESS:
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

    def _fail(self, error: BaseException, events: list[str]) -> BuyWorkflowMockResult:
        self.context.mark_failed(error, reason=StopReason.CRITICAL_ERROR)
        self._transition_if_allowed(WorkflowState.FAILED, "mock buy workflow failed")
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
            raise BuyWorkflowMockError("Stop condition result did not include a reason.")
        if reason == StopReason.SUCCESS:
            return StopReason.BUY_SUCCESS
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
    ) -> BuyWorkflowMockResult:
        assert self.state_machine is not None
        metadata = deepcopy(self.metadata)
        metadata.setdefault("official_workflow", self._official_workflow_metadata())
        if extra_metadata:
            metadata.update(deepcopy(extra_metadata))
        return BuyWorkflowMockResult(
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
                "last_price_label": "LastMaxPrice",
                "current_price_label": "CurrentMaxPrice",
                "comparison": "CurrentMaxPrice != LastMaxPrice",
                "read_region_id": "B02",
            },
            "regions": {
                "favorite_row": row_region_id,
                "open_buy": "R04",
                "max_price_read": "B02",
                "price_input": "B03",
                "confirm_buy": "B05",
                "cancel_buy": "B06",
                "verify_order_table_last_row": "B08",
            },
            "unchanged_price_loop": {
                "condition": "CurrentMaxPrice == LastMaxPrice",
                "cancel_region_id": "B06",
                "reopen_region_id": "R04",
            },
            "success_verification": {
                "table_row": "last",
                "region_id": "B08",
                "condition": "price == CurrentMaxPrice and quantity < 5",
            },
            "trace_labels": list(BUY_OFFICIAL_TRACE_LABELS),
        }
