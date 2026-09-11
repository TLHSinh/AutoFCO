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
    TimeoutRecoveryConfig,
    normalize_reset_window_time,
)


CONFIRM_SELL_TOKEN = "CONFIRM_SINGLE_SELL"
TRUSTED_MIN_PRICE_CLICK_TOKEN = "TRUST_SELL_MIN_PRICE_CLICK"
FAVORITE_SELL_CAPABILITY = "favorite_sell"


class LiveSellMode(StrEnum):
    CLICK_SMOKE_TEST = "click-smoke-test"
    MONITOR_TEST = "monitor-test"
    RESET_PRICE_TEST = "reset-price-test"
    EXECUTE = "execute"


class LiveSellState(StrEnum):
    WAITING_FOR_START = "WAITING_FOR_START"
    ARMING = "ARMING"
    WAITING_FOR_GAME_FOREGROUND = "WAITING_FOR_GAME_FOREGROUND"
    GAME_FOREGROUND_ACQUIRED = "GAME_FOREGROUND_ACQUIRED"
    VERIFYING_WINDOW = "VERIFYING_WINDOW"
    SELECTING_PLAYER = "SELECTING_PLAYER"
    WAITING_FOR_PLAYER_SELECTION = "WAITING_FOR_PLAYER_SELECTION"
    OPENING_INITIAL_SELL_WINDOW = "OPENING_INITIAL_SELL_WINDOW"
    WAITING_FOR_SELL_WINDOW = "WAITING_FOR_SELL_WINDOW"
    READING_BASELINE_PRICE = "READING_BASELINE_PRICE"
    CLOSING_SELL_WINDOW = "CLOSING_SELL_WINDOW"
    MONITORING_RESET = "MONITORING_RESET"
    OPENING_SELL_WINDOW = "OPENING_SELL_WINDOW"
    READING_CURRENT_PRICE = "READING_CURRENT_PRICE"
    COMPARING_PRICE = "COMPARING_PRICE"
    NO_RESET = "NO_RESET"
    RESET_CANDIDATE_REJECTED = "RESET_CANDIDATE_REJECTED"
    TIMEOUT_OR_ROW_RELOAD_RECOVERY = "TIMEOUT_OR_ROW_RELOAD_RECOVERY"
    RESET_DETECTED = "RESET_DETECTED"
    SELECTING_NEW_MIN_PRICE = "SELECTING_NEW_MIN_PRICE"
    SUBMITTING_SELL_ONCE = "SUBMITTING_SELL_ONCE"
    WAITING_FOR_FAVORITE_PAGE = "WAITING_FOR_FAVORITE_PAGE"
    REOPENING_SELL_FOR_VERIFICATION = "REOPENING_SELL_FOR_VERIFICATION"
    VERIFYING_ORDER_ROW = "VERIFYING_ORDER_ROW"
    SUCCESS = "SUCCESS"
    SUBMITTED_NOT_VERIFIED = "SUBMITTED_NOT_VERIFIED"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"
    STOPPED = "STOPPED"
    MONITOR_TIMEOUT = "MONITOR_TIMEOUT"
    ABORTED = "ABORTED"
    ABORTED_AFTER_SUBMIT = "ABORTED_AFTER_SUBMIT"
    ERROR = "ERROR"
    ERROR_AFTER_SUBMIT = "ERROR_AFTER_SUBMIT"


@dataclass(frozen=True, slots=True)
class LiveSellConfig:
    mode: LiveSellMode | str
    favorite_row_index: int
    schedule: LiveBuySchedule
    timing: LiveBuyTiming = field(default_factory=LiveBuyTiming)
    adaptive_pacing: AdaptivePacingConfig = field(default_factory=AdaptivePacingConfig)
    submit_fast_path: SubmitFastPathConfig = field(default_factory=SubmitFastPathConfig)
    timeout_recovery: TimeoutRecoveryConfig = field(default_factory=TimeoutRecoveryConfig)
    title_contains: str = "FC ONLINE"
    tolerance_px: int = 5
    ocr_retry_limit: int = 3
    success_quantity_less_than: int = 3
    enable_real_actions: bool = False
    allow_submit_sell: bool = False
    confirm_submit_token: str | None = None
    trusted_min_price_click_token: str | None = None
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
    favorite_page_ready_policy: str = "verify"
    row_reload_on_reset_candidate_rejected: bool = False

    def __post_init__(self) -> None:
        try:
            mode = self.mode if isinstance(self.mode, LiveSellMode) else LiveSellMode(str(self.mode))
        except ValueError as exc:
            raise LiveBuyWorkflowError("Unsupported live SELL mode.") from exc
        object.__setattr__(self, "mode", mode)
        if isinstance(self.favorite_row_index, bool) or not isinstance(self.favorite_row_index, int):
            raise LiveBuyWorkflowError("favorite_row_index must be an integer from 1 through 14.")
        if not 1 <= self.favorite_row_index <= 14:
            raise LiveBuyWorkflowError("favorite_row_index must be from 1 through 14.")
        if not isinstance(self.schedule, LiveBuySchedule):
            raise LiveBuyWorkflowError("A live SELL schedule is required.")
        if not isinstance(self.timing, LiveBuyTiming):
            raise LiveBuyWorkflowError("Live SELL timing must use LiveBuyTiming.")
        if not isinstance(self.adaptive_pacing, AdaptivePacingConfig):
            raise LiveBuyWorkflowError("Live SELL adaptive pacing must use AdaptivePacingConfig.")
        if not isinstance(self.submit_fast_path, SubmitFastPathConfig):
            raise LiveBuyWorkflowError("Live SELL submit-fast-path must use SubmitFastPathConfig.")
        if not isinstance(self.timeout_recovery, TimeoutRecoveryConfig):
            raise LiveBuyWorkflowError("Live SELL timeout recovery must use TimeoutRecoveryConfig.")
        for name in (
            "enable_real_actions",
            "allow_submit_sell",
            "interactive_arm_confirmed",
            "allow_unvalidated_profile_diagnostic",
            "row_reload_on_reset_candidate_rejected",
        ):
            if not isinstance(getattr(self, name), bool):
                raise LiveBuyWorkflowError(f"{name} must be a boolean.")
        if not isinstance(self.title_contains, str) or not self.title_contains.strip():
            raise LiveBuyWorkflowError("title_contains is required for live SELL.")
        if not isinstance(self.selected_profile_context, dict):
            raise LiveBuyWorkflowError("selected_profile_context must be a dictionary.")
        object.__setattr__(self, "selected_profile_context", deepcopy(self.selected_profile_context))
        capability_status = str(self.workflow_capability_status).strip().lower()
        object.__setattr__(self, "workflow_capability_status", capability_status)
        if capability_status not in {"validated", "unvalidated"}:
            raise LiveBuyWorkflowError("Favorite SELL capability status is invalid.")
        if capability_status == "unvalidated" and (
            mode != LiveSellMode.MONITOR_TEST or not self.allow_unvalidated_profile_diagnostic
        ):
            raise LiveBuyWorkflowError(
                "Unvalidated Favorite SELL is allowed only in monitor-test with explicit diagnostic opt-in."
            )
        if self.favorite_page_ready_policy not in {"verify", "delay-only"}:
            raise LiveBuyWorkflowError("Unsupported favorite-page readiness policy.")
        if self.enable_real_actions and not self.interactive_arm_confirmed:
            raise LiveBuyWorkflowError("Real SELL actions require exact interactive arming.")
        if isinstance(self.success_quantity_less_than, bool) or not isinstance(self.success_quantity_less_than, int):
            raise LiveBuyWorkflowError("SELL success quantity threshold must be a positive integer.")
        if self.success_quantity_less_than <= 0:
            raise LiveBuyWorkflowError("SELL success quantity threshold must be positive.")
        if isinstance(self.ocr_retry_limit, bool) or not isinstance(self.ocr_retry_limit, int) or self.ocr_retry_limit < 1:
            raise LiveBuyWorkflowError("SELL OCR retry limit must be a positive integer.")
        if isinstance(self.tolerance_px, bool) or not isinstance(self.tolerance_px, int) or self.tolerance_px < 0:
            raise LiveBuyWorkflowError("SELL tolerance must be a non-negative integer.")
        if not self.reset_window_enabled:
            if self.timing.max_iterations <= 0 or self.timing.max_monitor_seconds <= 0:
                raise LiveBuyWorkflowError(
                    "SELL max_iterations and max_monitor_seconds must be positive unless reset-window mode is enabled."
                )
        if (self.reset_window_start is None) != (self.reset_window_end is None):
            raise LiveBuyWorkflowError("reset_window_start and reset_window_end must be supplied together.")
        if self.reset_window_start is not None and self.reset_window_end is not None:
            start, _ = normalize_reset_window_time(self.reset_window_start, field_name="reset_window_start")
            end, _ = normalize_reset_window_time(self.reset_window_end, field_name="reset_window_end")
            object.__setattr__(self, "reset_window_start", start)
            object.__setattr__(self, "reset_window_end", end)
        if mode in {LiveSellMode.MONITOR_TEST, LiveSellMode.RESET_PRICE_TEST, LiveSellMode.EXECUTE}:
            if self.reset_ratio_min is None or self.reset_ratio_max is None:
                raise LiveBuyWorkflowError("SELL monitoring requires explicit reset ratio bounds.")
            if (
                isinstance(self.reset_ratio_min, bool)
                or isinstance(self.reset_ratio_max, bool)
                or not isinstance(self.reset_ratio_min, (int, float))
                or not isinstance(self.reset_ratio_max, (int, float))
            ):
                raise LiveBuyWorkflowError("SELL reset ratio bounds must be numeric.")
            ratio_min = float(self.reset_ratio_min)
            ratio_max = float(self.reset_ratio_max)
            if ratio_min <= 0 or ratio_max <= 0 or ratio_min > ratio_max:
                raise LiveBuyWorkflowError("SELL reset ratio bounds are invalid.")
            object.__setattr__(self, "reset_ratio_min", ratio_min)
            object.__setattr__(self, "reset_ratio_max", ratio_max)
        if mode == LiveSellMode.EXECUTE:
            if not self.submit_permission:
                raise LiveBuyWorkflowError("SELL submission gates are not satisfied.")
            if not self.trusted_min_price_click_permission:
                raise LiveBuyWorkflowError("Trusted SELL min-price-click gate is not satisfied.")
        if self.submit_fast_path.enabled and mode != LiveSellMode.EXECUTE:
            raise LiveBuyWorkflowError("SELL submit-fast-path is execute-only.")

    @property
    def row_target_id(self) -> str:
        return f"favorite.player_row_{self.favorite_row_index:02d}"

    @property
    def submit_permission(self) -> bool:
        return bool(
            self.mode == LiveSellMode.EXECUTE
            and self.enable_real_actions
            and self.interactive_arm_confirmed
            and self.allow_submit_sell
            and self.confirm_submit_token == CONFIRM_SELL_TOKEN
        )

    @property
    def trusted_min_price_click_permission(self) -> bool:
        return bool(
            self.mode == LiveSellMode.EXECUTE
            and self.trusted_min_price_click_token == TRUSTED_MIN_PRICE_CLICK_TOKEN
        )

    @property
    def reset_window_enabled(self) -> bool:
        return self.reset_window_start is not None and self.reset_window_end is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow": "sell",
            "mode": self.mode.value,
            "favorite_row_index": self.favorite_row_index,
            "row_target_id": self.row_target_id,
            "timing": self.timing.to_dict(),
            "adaptive_pacing": self.adaptive_pacing.to_dict(),
            "submit_fast_path": self.submit_fast_path.to_dict(),
            "timeout_recovery": self.timeout_recovery.to_dict(),
            "success_quantity_less_than": self.success_quantity_less_than,
            "enable_real_actions": self.enable_real_actions,
            "submit_permission": self.submit_permission,
            "trusted_min_price_click_permission": self.trusted_min_price_click_permission,
            "reset_ratio_min": self.reset_ratio_min,
            "reset_ratio_max": self.reset_ratio_max,
            "reset_window_start": self.reset_window_start,
            "reset_window_end": self.reset_window_end,
            "fixed_profile_path": self.fixed_profile_path,
            "digit_template_template_dir": self.digit_template_template_dir,
            "selected_profile_context": deepcopy(self.selected_profile_context),
            "workflow_capability_status": self.workflow_capability_status,
            "allow_unvalidated_profile_diagnostic": self.allow_unvalidated_profile_diagnostic,
            "favorite_page_ready_policy": self.favorite_page_ready_policy,
            "row_reload_on_reset_candidate_rejected": self.row_reload_on_reset_candidate_rejected,
        }


@dataclass(slots=True)
class SellSubmissionGuard:
    armed_run_id: str
    submission_allowed: bool
    submission_attempted: bool = False
    confirmation_click_count: int = 0
    confirmation_clicked_at: datetime | None = None
    submission_price: int | None = None

    def prepare_confirmation(self, price_base_value: int) -> None:
        if not self.submission_allowed:
            raise LiveBuyWorkflowError("SELL submission is not allowed by the active gates.")
        if self.submission_attempted or self.confirmation_click_count:
            raise LiveBuyWorkflowError("A second SELL confirmation attempt is forbidden.")
        if price_base_value <= 0:
            raise LiveBuyWorkflowError("SELL submission price must be positive.")
        self.submission_attempted = True
        self.submission_price = price_base_value

    def record_confirmation_clicked(self, timestamp: datetime) -> None:
        if not self.submission_attempted or self.confirmation_click_count:
            raise LiveBuyWorkflowError("Invalid or duplicate SELL confirmation click.")
        self.confirmation_click_count = 1
        self.confirmation_clicked_at = timestamp

    def to_dict(self) -> dict[str, Any]:
        return {
            "armed_run_id": self.armed_run_id,
            "submission_allowed": self.submission_allowed,
            "submission_attempted": self.submission_attempted,
            "confirmation_click_count": self.confirmation_click_count,
            "confirmation_clicked_at": self.confirmation_clicked_at.isoformat() if self.confirmation_clicked_at else None,
            "submission_price": self.submission_price,
        }


@dataclass(slots=True)
class ResetMinPriceSelectionGuard:
    armed_run_id: str
    selection_attempted: bool = False
    selection_click_count: int = 0
    selected_price: int | None = None
    selection_clicked_at: datetime | None = None

    def prepare_selection(self, price_base_value: int) -> None:
        if self.selection_attempted or self.selection_click_count:
            raise LiveBuyWorkflowError("A second SELL min-price selection attempt is forbidden.")
        if price_base_value <= 0:
            raise LiveBuyWorkflowError("SELL reset price must be positive.")
        self.selection_attempted = True
        self.selected_price = price_base_value

    def record_selection_clicked(self, timestamp: datetime) -> None:
        if not self.selection_attempted or self.selection_click_count:
            raise LiveBuyWorkflowError("Invalid or duplicate SELL min-price click.")
        self.selection_click_count = 1
        self.selection_clicked_at = timestamp

    def to_dict(self) -> dict[str, Any]:
        return {
            "armed_run_id": self.armed_run_id,
            "selection_attempted": self.selection_attempted,
            "selection_click_count": self.selection_click_count,
            "selected_price": self.selected_price,
            "selection_clicked_at": self.selection_clicked_at.isoformat() if self.selection_clicked_at else None,
        }


@dataclass(frozen=True, slots=True)
class LiveSellEvent:
    run_id: str
    timestamp: datetime
    monotonic_timestamp: float
    mode: str
    state: str
    iteration: int
    event_type: str
    target_id: str | None = None
    raw_ocr_text: str | None = None
    parsed_price: int | None = None
    parsed_quantity: int | None = None
    last_min_price: int | None = None
    current_min_price: int | None = None
    submission_attempted: bool = False
    confirmation_click_count: int = 0
    message: str = ""
    result: str | None = None
    diagnostic_only: bool = True
    real_action: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "timestamp": self.timestamp.isoformat(),
            "monotonic_timestamp": self.monotonic_timestamp,
            "workflow": "sell",
            "mode": self.mode,
            "state": self.state,
            "iteration": self.iteration,
            "event_type": self.event_type,
            "target_id": self.target_id,
            "raw_ocr_text": self.raw_ocr_text,
            "parsed_price": self.parsed_price,
            "parsed_quantity": self.parsed_quantity,
            "LastMinPrice": self.last_min_price,
            "CurrentMinPrice": self.current_min_price,
            "submission_attempted": self.submission_attempted,
            "confirmation_click_count": self.confirmation_click_count,
            "message": self.message,
            "result": self.result,
            "diagnostic_only": self.diagnostic_only,
            "real_action": self.real_action,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class LiveSellResult:
    run_id: str
    final_state: LiveSellState
    success: bool
    stop_reason: str
    message: str
    last_min_price: int | None
    current_min_price: int | None
    iteration: int
    submission_guard: dict[str, Any]
    reset_price_selection_guard: dict[str, Any]
    events: tuple[LiveSellEvent, ...]
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "events", tuple(self.events))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "workflow": "sell",
            "final_state": self.final_state.value,
            "success": self.success,
            "stop_reason": self.stop_reason,
            "message": self.message,
            "LastMinPrice": self.last_min_price,
            "CurrentMinPrice": self.current_min_price,
            "iteration": self.iteration,
            "submission_guard": deepcopy(self.submission_guard),
            "reset_price_selection_guard": deepcopy(self.reset_price_selection_guard),
            "events": [item.to_dict() for item in self.events],
            "metadata": deepcopy(self.metadata),
        }
