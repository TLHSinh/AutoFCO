from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from fc_auto.workflow.live_buy_models import (
    AdaptivePacingConfig,
    LiveBuySchedule,
    LiveBuyTiming,
    LiveBuyWorkflowError,
    SubmitFastPathConfig,
    normalize_reset_window_time,
)


CONFIRM_SINGLE_SELL_TOKEN = "CONFIRM_SINGLE_SELL"
TRUSTED_SELL_MIN_PRICE_CLICK_TOKEN = "TRUST_SELL_MIN_PRICE_CLICK"
LIST_ORDER_BUY_CAPABILITY = "list_order_buy"
LIST_ORDER_SELL_CAPABILITY = "list_order_sell"


class ListOrderSide(StrEnum):
    BUY = "buy"
    SELL = "sell"


class ListOrderMode(StrEnum):
    MONITOR_TEST = "monitor-test"
    RESET_PRICE_TEST = "reset-price-test"
    EXECUTE = "execute"


class ListOrderState(StrEnum):
    WAITING_FOR_START = "WAITING_FOR_START"
    ARMING = "ARMING"
    WAITING_FOR_GAME_FOREGROUND = "WAITING_FOR_GAME_FOREGROUND"
    VERIFYING_WINDOW = "VERIFYING_WINDOW"
    HOVERING_ORDER_ROW = "HOVERING_ORDER_ROW"
    OPENING_INITIAL_ORDER_WINDOW = "OPENING_INITIAL_ORDER_WINDOW"
    WAITING_FOR_ORDER_WINDOW = "WAITING_FOR_ORDER_WINDOW"
    READING_BASELINE_PRICE = "READING_BASELINE_PRICE"
    CLOSING_ORDER_WINDOW = "CLOSING_ORDER_WINDOW"
    MONITORING_RESET = "MONITORING_RESET"
    OPENING_ORDER_WINDOW = "OPENING_ORDER_WINDOW"
    READING_CURRENT_PRICE = "READING_CURRENT_PRICE"
    COMPARING_PRICE = "COMPARING_PRICE"
    NO_RESET = "NO_RESET"
    RESET_CANDIDATE_REJECTED = "RESET_CANDIDATE_REJECTED"
    RESET_DETECTED = "RESET_DETECTED"
    SELECTING_RESET_PRICE = "SELECTING_RESET_PRICE"
    SUBMITTING_ONCE = "SUBMITTING_ONCE"
    VERIFYING_ORDER_ROW = "VERIFYING_ORDER_ROW"
    SUCCESS = "SUCCESS"
    SUBMITTED_NOT_VERIFIED = "SUBMITTED_NOT_VERIFIED"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"
    STOPPED = "STOPPED"
    ABORTED = "ABORTED"
    ABORTED_AFTER_SUBMIT = "ABORTED_AFTER_SUBMIT"
    ERROR = "ERROR"
    ERROR_AFTER_SUBMIT = "ERROR_AFTER_SUBMIT"


@dataclass(frozen=True, slots=True)
class LiveListOrderConfig:
    side: ListOrderSide | str
    mode: ListOrderMode | str
    list_order_row_index: int
    schedule: LiveBuySchedule
    timing: LiveBuyTiming = field(default_factory=LiveBuyTiming)
    adaptive_pacing: AdaptivePacingConfig = field(default_factory=AdaptivePacingConfig)
    submit_fast_path: SubmitFastPathConfig = field(default_factory=SubmitFastPathConfig)
    title_contains: str = "FC ONLINE"
    tolerance_px: int = 5
    ocr_retry_limit: int = 3
    reorder_hover_delay_ms: int = 20
    success_quantity_less_than: int | None = None
    enable_real_actions: bool = False
    allow_submit_buy: bool = False
    allow_submit_sell: bool = False
    confirm_submit_token: str | None = None
    trusted_price_click_token: str | None = None
    interactive_arm_confirmed: bool = False
    reset_ratio_min: float | None = None
    reset_ratio_max: float | None = None
    reset_window_start: str | None = None
    reset_window_end: str | None = None
    fixed_profile_path: str = ""
    digit_template_template_dir: str = ""
    selected_profile_context: dict[str, Any] = field(default_factory=dict)
    workflow_capability_status: str = "unvalidated"
    allow_unvalidated_profile_diagnostic: bool = False
    list_order_page_ready_policy: str = "verify"
    skip_reorder_button_readiness: bool = False

    def __post_init__(self) -> None:
        try:
            side = self.side if isinstance(self.side, ListOrderSide) else ListOrderSide(str(self.side))
            mode = self.mode if isinstance(self.mode, ListOrderMode) else ListOrderMode(str(self.mode))
        except ValueError as exc:
            raise LiveBuyWorkflowError("Unsupported List Order workflow or mode.") from exc
        object.__setattr__(self, "side", side)
        object.__setattr__(self, "mode", mode)
        if not isinstance(self.list_order_row_index, int) or isinstance(self.list_order_row_index, bool):
            raise LiveBuyWorkflowError("list_order_row_index must be an integer from 1 through 6.")
        if not 1 <= self.list_order_row_index <= 6:
            raise LiveBuyWorkflowError("Only List Order rows 1 through 6 are supported.")
        if not isinstance(self.schedule, LiveBuySchedule):
            raise LiveBuyWorkflowError("A List Order schedule is required.")
        if not isinstance(self.timing, LiveBuyTiming):
            raise LiveBuyWorkflowError("List Order timing must use LiveBuyTiming.")
        if self.coordinate_mode != "physical":
            raise LiveBuyWorkflowError("List Order workflows require physical coordinates without runtime scaling.")
        if self.workflow_capability_status not in {"validated", "unvalidated"}:
            raise LiveBuyWorkflowError("List Order workflow capability status is invalid.")
        if not isinstance(self.allow_unvalidated_profile_diagnostic, bool):
            raise LiveBuyWorkflowError("allow_unvalidated_profile_diagnostic must be a boolean.")
        if self.workflow_capability_status == "unvalidated":
            if mode != ListOrderMode.MONITOR_TEST or not self.allow_unvalidated_profile_diagnostic:
                raise LiveBuyWorkflowError(
                    "An unvalidated List Order capability is allowed only for explicitly permitted "
                    "monitor-test diagnostics."
                )
        if self.list_order_page_ready_policy != "verify":
            raise LiveBuyWorkflowError("List Order page readiness must use visual verification.")
        if not isinstance(self.skip_reorder_button_readiness, bool):
            raise LiveBuyWorkflowError("skip_reorder_button_readiness must be a boolean.")
        if (
            not isinstance(self.reorder_hover_delay_ms, int)
            or isinstance(self.reorder_hover_delay_ms, bool)
            or self.reorder_hover_delay_ms < 0
        ):
            raise LiveBuyWorkflowError("reorder_hover_delay_ms must be an integer >= 0.")
        if self.enable_real_actions and not self.interactive_arm_confirmed:
            raise LiveBuyWorkflowError("Real List Order actions require exact interactive arming.")
        if mode == ListOrderMode.EXECUTE:
            if self.reset_ratio_min is None or self.reset_ratio_max is None:
                raise LiveBuyWorkflowError("List Order execute requires reset ratio bounds.")
            if self.reset_ratio_min <= 0 or self.reset_ratio_max <= 0 or self.reset_ratio_min > self.reset_ratio_max:
                raise LiveBuyWorkflowError("List Order reset ratio bounds are invalid.")
            if not self.submit_permission:
                raise LiveBuyWorkflowError(f"{side.value.upper()} submission gates are not satisfied.")
            if not self.trusted_price_click_permission:
                raise LiveBuyWorkflowError(f"Trusted {side.value.upper()} price-click gate is not satisfied.")
        if self.submit_fast_path.enabled and mode != ListOrderMode.EXECUTE:
            raise LiveBuyWorkflowError("List Order submit-fast-path is execute-only.")
        threshold = self.success_quantity_less_than
        if threshold is None:
            threshold = 5 if side == ListOrderSide.BUY else 3
            object.__setattr__(self, "success_quantity_less_than", threshold)
        if not isinstance(threshold, int) or isinstance(threshold, bool) or threshold <= 0:
            raise LiveBuyWorkflowError("success_quantity_less_than must be a positive integer.")
        if not isinstance(self.selected_profile_context, dict):
            raise LiveBuyWorkflowError("selected_profile_context must be a dictionary.")
        object.__setattr__(self, "selected_profile_context", deepcopy(self.selected_profile_context))
        if (self.reset_window_start is None) != (self.reset_window_end is None):
            raise LiveBuyWorkflowError("reset_window_start and reset_window_end must be supplied together.")
        if self.reset_window_start is not None and self.reset_window_end is not None:
            start, _ = normalize_reset_window_time(self.reset_window_start, field_name="reset_window_start")
            end, _ = normalize_reset_window_time(self.reset_window_end, field_name="reset_window_end")
            object.__setattr__(self, "reset_window_start", start)
            object.__setattr__(self, "reset_window_end", end)

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow": self.workflow_name,
            "side": self.side.value,
            "mode": self.mode.value,
            "list_order_row_index": self.list_order_row_index,
            "hover_target_id": self.hover_target_id,
            "reorder_target_id": self.reorder_target_id,
            "price_target_id": self.price_target_id,
            "price_click_target_id": self.price_click_target_id,
            "confirm_target_id": self.confirm_target_id,
            "cancel_target_id": self.cancel_target_id,
            "order_row_target_id": self.order_row_target_id,
            "timing": self.timing.to_dict(),
            "adaptive_pacing": self.adaptive_pacing.to_dict(),
            "submit_fast_path": self.submit_fast_path.to_dict(),
            "title_contains": self.title_contains,
            "tolerance_px": self.tolerance_px,
            "ocr_retry_limit": self.ocr_retry_limit,
            "reorder_hover_delay_ms": self.reorder_hover_delay_ms,
            "success_quantity_less_than": self.success_quantity_less_than,
            "enable_real_actions": self.enable_real_actions,
            "submit_permission": self.submit_permission,
            "trusted_price_click_permission": self.trusted_price_click_permission,
            "reset_ratio_min": self.reset_ratio_min,
            "reset_ratio_max": self.reset_ratio_max,
            "reset_window_start": self.reset_window_start,
            "reset_window_end": self.reset_window_end,
            "fixed_profile_path": self.fixed_profile_path,
            "digit_template_template_dir": self.digit_template_template_dir,
            "coordinate_mode": self.coordinate_mode,
            "selected_profile_context": deepcopy(self.selected_profile_context),
            "workflow_capability_status": self.workflow_capability_status,
            "allow_unvalidated_profile_diagnostic": self.allow_unvalidated_profile_diagnostic,
            "list_order_page_ready_policy": self.list_order_page_ready_policy,
            "skip_reorder_button_readiness": self.skip_reorder_button_readiness,
        }

    @property
    def coordinate_mode(self) -> str:
        return "physical"

    @property
    def reset_window_enabled(self) -> bool:
        return self.reset_window_start is not None and self.reset_window_end is not None

    @property
    def workflow_name(self) -> str:
        return f"list-order-{self.side.value}"

    @property
    def capability_name(self) -> str:
        return LIST_ORDER_BUY_CAPABILITY if self.side == ListOrderSide.BUY else LIST_ORDER_SELL_CAPABILITY

    @property
    def reorder_target_id(self) -> str:
        return f"list_order.reorder_button_row_{self.list_order_row_index:02d}"

    @property
    def hover_target_id(self) -> str:
        return self.reorder_target_id

    @property
    def price_target_id(self) -> str:
        return "buy.max_price" if self.side == ListOrderSide.BUY else "sell.min_price"

    @property
    def price_click_target_id(self) -> str:
        return "buy.max_price_click" if self.side == ListOrderSide.BUY else "sell.min_price_click"

    @property
    def confirm_target_id(self) -> str:
        return "buy.confirm_button" if self.side == ListOrderSide.BUY else "sell.confirm_button"

    @property
    def cancel_target_id(self) -> str:
        return "buy.cancel_button" if self.side == ListOrderSide.BUY else "sell.cancel_button"

    @property
    def order_row_target_id(self) -> str:
        return "buy.order_table_last_row" if self.side == ListOrderSide.BUY else "sell.order_table_first_row"

    @property
    def submit_permission(self) -> bool:
        if self.mode != ListOrderMode.EXECUTE or not self.enable_real_actions or not self.interactive_arm_confirmed:
            return False
        if self.side == ListOrderSide.BUY:
            return self.allow_submit_buy and self.confirm_submit_token == "CONFIRM_SINGLE_BUY"
        return self.allow_submit_sell and self.confirm_submit_token == CONFIRM_SINGLE_SELL_TOKEN

    @property
    def trusted_price_click_permission(self) -> bool:
        expected = "TRUST_BUY_MAX_PRICE_CLICK" if self.side == ListOrderSide.BUY else TRUSTED_SELL_MIN_PRICE_CLICK_TOKEN
        return self.mode == ListOrderMode.EXECUTE and self.trusted_price_click_token == expected


@dataclass(slots=True)
class SingleOrderSubmissionGuard:
    armed_run_id: str
    side: ListOrderSide
    submission_allowed: bool
    submission_attempted: bool = False
    confirmation_click_count: int = 0
    confirmation_clicked_at: datetime | None = None
    submission_target: str | None = None
    submission_price: int | None = None

    def prepare_confirmation(self, *, target_id: str, price_base_value: int) -> None:
        if not self.submission_allowed:
            raise LiveBuyWorkflowError(f"{self.side.value.upper()} submission is not allowed by the active gates.")
        if self.submission_attempted or self.confirmation_click_count:
            raise LiveBuyWorkflowError("A second List Order confirmation attempt is forbidden.")
        if not isinstance(price_base_value, int) or isinstance(price_base_value, bool) or price_base_value <= 0:
            raise LiveBuyWorkflowError("Submission price must be positive.")
        self.submission_attempted = True
        self.submission_target = target_id
        self.submission_price = price_base_value

    def record_confirmation_clicked(self, timestamp: datetime) -> None:
        if not self.submission_attempted:
            raise LiveBuyWorkflowError("Submission intent must be recorded before confirmation.")
        if self.confirmation_click_count:
            raise LiveBuyWorkflowError("A second List Order confirmation click is forbidden.")
        self.confirmation_click_count = 1
        self.confirmation_clicked_at = timestamp

    def to_dict(self) -> dict[str, Any]:
        return {
            "armed_run_id": self.armed_run_id,
            "side": self.side.value,
            "submission_allowed": self.submission_allowed,
            "submission_attempted": self.submission_attempted,
            "confirmation_click_count": self.confirmation_click_count,
            "confirmation_clicked_at": self.confirmation_clicked_at.isoformat() if self.confirmation_clicked_at else None,
            "submission_target": self.submission_target,
            "submission_price": self.submission_price,
        }


@dataclass(slots=True)
class ListOrderPriceSelectionGuard:
    armed_run_id: str
    selection_attempted: bool = False
    selection_click_count: int = 0
    selected_price: int | None = None
    target_id: str | None = None
    selection_clicked_at: datetime | None = None

    def prepare_selection(self, *, target_id: str, price_base_value: int) -> None:
        if self.selection_attempted or self.selection_click_count:
            raise LiveBuyWorkflowError("A second List Order reset-price selection attempt is forbidden.")
        if not isinstance(price_base_value, int) or isinstance(price_base_value, bool) or price_base_value <= 0:
            raise LiveBuyWorkflowError("Reset selection price must be positive.")
        self.selection_attempted = True
        self.target_id = target_id
        self.selected_price = price_base_value

    def record_selection_clicked(self, timestamp: datetime) -> None:
        if not self.selection_attempted or self.selection_click_count:
            raise LiveBuyWorkflowError("Invalid or duplicate List Order reset-price click.")
        self.selection_click_count = 1
        self.selection_clicked_at = timestamp

    def to_dict(self) -> dict[str, Any]:
        return {
            "armed_run_id": self.armed_run_id,
            "selection_attempted": self.selection_attempted,
            "selection_click_count": self.selection_click_count,
            "selected_price": self.selected_price,
            "target_id": self.target_id,
            "selection_clicked_at": self.selection_clicked_at.isoformat() if self.selection_clicked_at else None,
        }


@dataclass(frozen=True, slots=True)
class LiveListOrderEvent:
    run_id: str
    timestamp: datetime
    monotonic_timestamp: float
    workflow: str
    side: str
    mode: str
    state: str
    iteration: int
    event_type: str
    target_id: str | None = None
    raw_ocr_text: str | None = None
    parsed_price: int | None = None
    parsed_quantity: int | None = None
    last_price: int | None = None
    current_price: int | None = None
    submission_attempted: bool = False
    confirmation_click_count: int = 0
    message: str = ""
    result: str | None = None
    diagnostic_only: bool = True
    real_action: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "timestamp": self.timestamp.isoformat(),
            "monotonic_timestamp": self.monotonic_timestamp,
            "workflow": self.workflow,
            "side": self.side,
            "mode": self.mode,
            "state": self.state,
            "iteration": self.iteration,
            "event_type": self.event_type,
            "target_id": self.target_id,
            "raw_ocr_text": self.raw_ocr_text,
            "parsed_price": self.parsed_price,
            "parsed_quantity": self.parsed_quantity,
            "LastPrice": self.last_price,
            "CurrentPrice": self.current_price,
            "submission_attempted": self.submission_attempted,
            "confirmation_click_count": self.confirmation_click_count,
            "message": self.message,
            "result": self.result,
            "diagnostic_only": self.diagnostic_only,
            "real_action": self.real_action,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class LiveListOrderResult:
    run_id: str
    workflow: str
    final_state: ListOrderState
    success: bool
    stop_reason: str
    message: str
    last_price: int | None
    current_price: int | None
    iteration: int
    submission_guard: dict[str, Any]
    selection_guard: dict[str, Any]
    events: tuple[LiveListOrderEvent, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "workflow": self.workflow,
            "final_state": self.final_state.value,
            "success": self.success,
            "stop_reason": self.stop_reason,
            "message": self.message,
            "LastPrice": self.last_price,
            "CurrentPrice": self.current_price,
            "iteration": self.iteration,
            "submission_guard": deepcopy(self.submission_guard),
            "selection_guard": deepcopy(self.selection_guard),
            "events": [item.to_dict() for item in self.events],
        }
