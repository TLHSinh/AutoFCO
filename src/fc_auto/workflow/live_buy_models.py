from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from enum import StrEnum
from typing import Any


class LiveBuyWorkflowError(RuntimeError):
    """Raised when a controlled live BUY run cannot continue safely."""


class LiveBuyState(StrEnum):
    WAITING_FOR_START = "WAITING_FOR_START"
    ARMING = "ARMING"
    WAITING_FOR_GAME_FOREGROUND = "WAITING_FOR_GAME_FOREGROUND"
    GAME_FOREGROUND_ACQUIRED = "GAME_FOREGROUND_ACQUIRED"
    VERIFYING_WINDOW = "VERIFYING_WINDOW"
    SELECTING_PLAYER = "SELECTING_PLAYER"
    WAITING_FOR_PLAYER_SELECTION = "WAITING_FOR_PLAYER_SELECTION"
    OPENING_INITIAL_BUY_WINDOW = "OPENING_INITIAL_BUY_WINDOW"
    WAITING_FOR_BUY_WINDOW = "WAITING_FOR_BUY_WINDOW"
    READING_BASELINE_PRICE = "READING_BASELINE_PRICE"
    CLOSING_INITIAL_BUY_WINDOW = "CLOSING_INITIAL_BUY_WINDOW"
    MONITORING_RESET = "MONITORING_RESET"
    OPENING_BUY_WINDOW = "OPENING_BUY_WINDOW"
    READING_CURRENT_PRICE = "READING_CURRENT_PRICE"
    COMPARING_PRICE = "COMPARING_PRICE"
    NO_RESET = "NO_RESET"
    CLOSING_BUY_WINDOW = "CLOSING_BUY_WINDOW"
    RESET_DETECTED = "RESET_DETECTED"
    MONITOR_TEST_COMPLETED = "MONITOR_TEST_COMPLETED"
    MONITOR_TIMEOUT = "MONITOR_TIMEOUT"
    SELECTING_NEW_MAX_PRICE = "SELECTING_NEW_MAX_PRICE"
    VERIFYING_PRICE_INPUT = "VERIFYING_PRICE_INPUT"
    SUBMITTING_BUY_ONCE = "SUBMITTING_BUY_ONCE"
    WAITING_FOR_FAVORITE_PAGE = "WAITING_FOR_FAVORITE_PAGE"
    REOPENING_BUY_FOR_VERIFICATION = "REOPENING_BUY_FOR_VERIFICATION"
    VERIFYING_ORDER_ROW = "VERIFYING_ORDER_ROW"
    SUCCESS = "SUCCESS"
    SUBMITTED_NOT_VERIFIED = "SUBMITTED_NOT_VERIFIED"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"
    ABORTED = "ABORTED"
    ABORTED_AFTER_SUBMIT = "ABORTED_AFTER_SUBMIT"
    ERROR = "ERROR"
    ERROR_AFTER_SUBMIT = "ERROR_AFTER_SUBMIT"
    STOPPED = "STOPPED"


TERMINAL_LIVE_BUY_STATES = frozenset(
    {
        LiveBuyState.SUCCESS,
        LiveBuyState.SUBMITTED_NOT_VERIFIED,
        LiveBuyState.VERIFICATION_FAILED,
        LiveBuyState.ABORTED,
        LiveBuyState.ABORTED_AFTER_SUBMIT,
        LiveBuyState.ERROR,
        LiveBuyState.ERROR_AFTER_SUBMIT,
        LiveBuyState.STOPPED,
    }
)


class LiveBuyMode(StrEnum):
    CLICK_SMOKE_TEST = "click-smoke-test"
    MONITOR_TEST = "monitor-test"
    EXECUTE = "execute"


@dataclass(frozen=True, slots=True)
class LiveBuyTiming:
    after_row_select_ms: int = 1000
    buy_window_open_timeout_ms: int = 4000
    after_open_click_ms: int = 700
    after_cancel_click_ms: int = 60
    after_max_price_click_ms: int = 60
    after_confirm_click_ms: int = 150
    favorite_page_timeout_ms: int = 2000
    ocr_retry_delay_ms: int = 150
    loop_delay_ms: int = 20
    max_monitor_seconds: int = 240
    max_iterations: int = 1000
    foreground_acquire_timeout_ms: int = 10000
    foreground_poll_ms: int = 100
    foreground_stable_ms: int = 300

    def __post_init__(self) -> None:
        settle_fields = (
            "after_row_select_ms",
            "after_open_click_ms",
            "after_cancel_click_ms",
            "after_max_price_click_ms",
            "after_confirm_click_ms",
            "ocr_retry_delay_ms",
            "loop_delay_ms",
        )
        for name in settle_fields:
            value = getattr(self, name)
            if not _is_int(value) or value < 10:
                raise LiveBuyWorkflowError(f"{name} must be an integer >= 10 ms.")
        for name in ("buy_window_open_timeout_ms", "favorite_page_timeout_ms", "max_monitor_seconds"):
            value = getattr(self, name)
            if not _is_int(value) or value <= 0:
                raise LiveBuyWorkflowError(f"{name} must be a positive integer.")
        if not _is_int(self.max_iterations) or self.max_iterations <= 0:
            raise LiveBuyWorkflowError("max_iterations must be a positive integer.")
        if not _is_int(self.foreground_acquire_timeout_ms) or self.foreground_acquire_timeout_ms <= 0:
            raise LiveBuyWorkflowError("foreground_acquire_timeout_ms must be a positive integer.")
        if not _is_int(self.foreground_poll_ms) or self.foreground_poll_ms < 20:
            raise LiveBuyWorkflowError("foreground_poll_ms must be an integer >= 20 ms.")
        if not _is_int(self.foreground_stable_ms) or self.foreground_stable_ms < self.foreground_poll_ms:
            raise LiveBuyWorkflowError("foreground_stable_ms must be >= foreground_poll_ms.")
        if self.foreground_stable_ms > self.foreground_acquire_timeout_ms:
            raise LiveBuyWorkflowError("foreground_stable_ms must be <= foreground_acquire_timeout_ms.")

    def to_dict(self) -> dict[str, int]:
        return {
            "after_row_select_ms": self.after_row_select_ms,
            "buy_window_open_timeout_ms": self.buy_window_open_timeout_ms,
            "after_open_click_ms": self.after_open_click_ms,
            "after_cancel_click_ms": self.after_cancel_click_ms,
            "after_max_price_click_ms": self.after_max_price_click_ms,
            "after_confirm_click_ms": self.after_confirm_click_ms,
            "favorite_page_timeout_ms": self.favorite_page_timeout_ms,
            "ocr_retry_delay_ms": self.ocr_retry_delay_ms,
            "loop_delay_ms": self.loop_delay_ms,
            "max_monitor_seconds": self.max_monitor_seconds,
            "max_iterations": self.max_iterations,
            "foreground_acquire_timeout_ms": self.foreground_acquire_timeout_ms,
            "foreground_poll_ms": self.foreground_poll_ms,
            "foreground_stable_ms": self.foreground_stable_ms,
        }


@dataclass(frozen=True, slots=True)
class LiveBuySchedule:
    reset_at: str | None = None
    reset_datetime: str | None = None
    start_now: bool = False
    start_before_seconds: int = 60
    late_start_grace_seconds: int = 10

    def __post_init__(self) -> None:
        supplied = sum(value is not None for value in (self.reset_at, self.reset_datetime))
        if not self.start_now and supplied != 1:
            raise LiveBuyWorkflowError(
                "Provide exactly one of reset_at or reset_datetime unless start_now is enabled."
            )
        if supplied > 1:
            raise LiveBuyWorkflowError("reset_at and reset_datetime cannot be used together.")
        if not _is_int(self.start_before_seconds) or self.start_before_seconds < 0:
            raise LiveBuyWorkflowError("start_before_seconds must be a non-negative integer.")
        if not _is_int(self.late_start_grace_seconds) or self.late_start_grace_seconds < 0:
            raise LiveBuyWorkflowError("late_start_grace_seconds must be a non-negative integer.")

    def resolve(self, now: datetime) -> tuple[datetime | None, datetime]:
        if self.start_now:
            return (None, now)
        reset = self._parse_reset(now)
        return (reset, reset - timedelta(seconds=self.start_before_seconds))

    def is_too_late(self, now: datetime, reset: datetime | None) -> bool:
        return reset is not None and now > reset + timedelta(seconds=self.late_start_grace_seconds)

    def _parse_reset(self, now: datetime) -> datetime:
        if self.reset_datetime is not None:
            try:
                parsed = datetime.fromisoformat(self.reset_datetime)
            except ValueError as exc:
                raise LiveBuyWorkflowError("reset_datetime must be an ISO-8601 datetime.") from exc
            if parsed.tzinfo is None and now.tzinfo is not None:
                parsed = parsed.replace(tzinfo=now.tzinfo)
            if parsed.tzinfo is not None and now.tzinfo is not None:
                parsed = parsed.astimezone(now.tzinfo)
            return parsed
        try:
            parsed_time = time.fromisoformat(self.reset_at or "")
        except ValueError as exc:
            raise LiveBuyWorkflowError("reset_at must use unambiguous HH:MM:SS format.") from exc
        if self.reset_at is None or len(self.reset_at.split(":")) != 3:
            raise LiveBuyWorkflowError("reset_at must use unambiguous HH:MM:SS format.")
        return datetime.combine(now.date(), parsed_time, tzinfo=now.tzinfo)

    def to_dict(self) -> dict[str, Any]:
        return {
            "reset_at": self.reset_at,
            "reset_datetime": self.reset_datetime,
            "start_now": self.start_now,
            "start_before_seconds": self.start_before_seconds,
            "late_start_grace_seconds": self.late_start_grace_seconds,
        }


@dataclass(frozen=True, slots=True)
class LiveBuyConfig:
    mode: LiveBuyMode | str
    favorite_row_index: int
    schedule: LiveBuySchedule
    timing: LiveBuyTiming = field(default_factory=LiveBuyTiming)
    title_contains: str = "FC ONLINE"
    tolerance_px: int = 5
    success_quantity_less_than: int = 5
    ocr_retry_limit: int = 3
    enable_real_actions: bool = False
    allow_submit_buy: bool = False
    confirm_submit_token: str | None = None
    interactive_arm_confirmed: bool = False
    fixed_profile_path: str = "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json"
    coordinate_mode: str = "physical"
    engine: str = "auto"

    def __post_init__(self) -> None:
        try:
            mode = self.mode if isinstance(self.mode, LiveBuyMode) else LiveBuyMode(str(self.mode))
        except ValueError as exc:
            raise LiveBuyWorkflowError(f"Unsupported live BUY mode: {self.mode}.") from exc
        object.__setattr__(self, "mode", mode)
        if not _is_int(self.favorite_row_index) or self.favorite_row_index < 1:
            raise LiveBuyWorkflowError("favorite_row_index must be a positive integer.")
        if not isinstance(self.schedule, LiveBuySchedule):
            raise LiveBuyWorkflowError("Live BUY schedule is required.")
        if not isinstance(self.timing, LiveBuyTiming):
            raise LiveBuyWorkflowError("Live BUY timing configuration is required.")
        if not isinstance(self.title_contains, str) or not self.title_contains.strip():
            raise LiveBuyWorkflowError("title_contains is required.")
        if not _is_int(self.tolerance_px) or self.tolerance_px < 0:
            raise LiveBuyWorkflowError("tolerance_px must be a non-negative integer.")
        if not _is_int(self.success_quantity_less_than) or self.success_quantity_less_than <= 0:
            raise LiveBuyWorkflowError("success_quantity_less_than must be a positive integer.")
        if not _is_int(self.ocr_retry_limit) or self.ocr_retry_limit < 1:
            raise LiveBuyWorkflowError("ocr_retry_limit must be a positive integer.")
        if self.coordinate_mode != "physical":
            raise LiveBuyWorkflowError("T-104A requires coordinate_mode physical.")
        for name in ("enable_real_actions", "allow_submit_buy", "interactive_arm_confirmed"):
            if not isinstance(getattr(self, name), bool):
                raise LiveBuyWorkflowError(f"{name} must be a boolean.")
        if self.enable_real_actions and not self.interactive_arm_confirmed:
            raise LiveBuyWorkflowError("Real actions require the exact interactive arm confirmation.")

    @property
    def row_target_id(self) -> str:
        return f"favorite.player_row_{self.favorite_row_index:02d}"

    @property
    def submit_permission(self) -> bool:
        return (
            self.mode == LiveBuyMode.EXECUTE
            and self.enable_real_actions
            and self.allow_submit_buy
            and self.confirm_submit_token == "CONFIRM_SINGLE_BUY"
            and self.interactive_arm_confirmed
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode.value,
            "favorite_row_index": self.favorite_row_index,
            "row_target_id": self.row_target_id,
            "schedule": self.schedule.to_dict(),
            "timing": self.timing.to_dict(),
            "title_contains": self.title_contains,
            "tolerance_px": self.tolerance_px,
            "success_quantity_less_than": self.success_quantity_less_than,
            "ocr_retry_limit": self.ocr_retry_limit,
            "enable_real_actions": self.enable_real_actions,
            "allow_submit_buy": self.allow_submit_buy,
            "confirm_submit_token_valid": self.confirm_submit_token == "CONFIRM_SINGLE_BUY",
            "interactive_arm_confirmed": self.interactive_arm_confirmed,
            "submit_permission": self.submit_permission,
            "fixed_profile_path": self.fixed_profile_path,
            "coordinate_mode": self.coordinate_mode,
            "engine": self.engine,
        }


@dataclass(frozen=True, slots=True)
class LivePriceRead:
    target_id: str
    raw_text: str
    base_value: int
    parsed_type: str
    b_value: int | None = None
    confidence: float | None = None
    preprocess_mode: str | None = None
    tesseract_config_id: str | None = None
    parse_source: str = "direct"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.target_id or not self.raw_text.strip():
            raise LiveBuyWorkflowError("A live price read requires target_id and raw_text.")
        if not _is_int(self.base_value) or self.base_value <= 0:
            raise LiveBuyWorkflowError("A live price read base_value must be positive.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "raw_text": self.raw_text,
            "base_value": self.base_value,
            "parsed_type": self.parsed_type,
            "b_value": self.b_value,
            "confidence": self.confidence,
            "preprocess_mode": self.preprocess_mode,
            "tesseract_config_id": self.tesseract_config_id,
            "parse_source": self.parse_source,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class LiveOrderRowRead:
    raw_text: str
    price_base_value: int
    quantity: int
    parse_source: str = "direct"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.raw_text.strip():
            raise LiveBuyWorkflowError("A live order-row read requires raw text.")
        if not _is_int(self.price_base_value) or self.price_base_value <= 0:
            raise LiveBuyWorkflowError("Order-row price must be positive.")
        if not _is_int(self.quantity) or self.quantity <= 0:
            raise LiveBuyWorkflowError("Order-row quantity must be positive.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_text": self.raw_text,
            "price_base_value": self.price_base_value,
            "quantity": self.quantity,
            "parse_source": self.parse_source,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class BuySubmissionGuard:
    armed_run_id: str
    submission_allowed: bool
    submission_attempted: bool = False
    confirmation_click_count: int = 0
    confirmation_clicked_at: datetime | None = None
    submission_target: str | None = None
    submission_price: int | None = None

    def prepare_confirmation(self, *, target_id: str, price_base_value: int) -> None:
        if not self.submission_allowed:
            raise LiveBuyWorkflowError("BUY submission is not allowed by the active gates.")
        if self.submission_attempted or self.confirmation_click_count != 0:
            raise LiveBuyWorkflowError("A BUY confirmation has already been attempted for this run.")
        if not _is_int(price_base_value) or price_base_value <= 0:
            raise LiveBuyWorkflowError("Submission price must be positive.")
        self.submission_attempted = True
        self.submission_target = target_id
        self.submission_price = price_base_value

    def record_confirmation_clicked(self, timestamp: datetime) -> None:
        if not self.submission_attempted:
            raise LiveBuyWorkflowError("Submission intent must be recorded before confirmation.")
        if self.confirmation_click_count != 0:
            raise LiveBuyWorkflowError("A second BUY confirmation click is forbidden.")
        self.confirmation_click_count = 1
        self.confirmation_clicked_at = timestamp

    def assert_no_second_confirmation(self) -> None:
        if self.submission_attempted or self.confirmation_click_count >= 1:
            raise LiveBuyWorkflowError("A second BUY confirmation request is forbidden.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "armed_run_id": self.armed_run_id,
            "submission_allowed": self.submission_allowed,
            "submission_attempted": self.submission_attempted,
            "confirmation_click_count": self.confirmation_click_count,
            "confirmation_clicked_at": (
                self.confirmation_clicked_at.isoformat() if self.confirmation_clicked_at else None
            ),
            "submission_target": self.submission_target,
            "submission_price": self.submission_price,
        }


@dataclass(frozen=True, slots=True)
class LiveBuyEvent:
    run_id: str
    timestamp: datetime
    monotonic_timestamp: float
    mode: str
    state: str
    iteration: int
    event_type: str
    target_id: str | None = None
    local_point: dict[str, int] | None = None
    local_region: dict[str, int] | None = None
    screen_point: dict[str, int] | None = None
    screen_region: dict[str, int] | None = None
    raw_ocr_text: str | None = None
    parsed_price: int | None = None
    parsed_quantity: int | None = None
    last_max_price: int | None = None
    current_max_price: int | None = None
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
            "workflow": "buy",
            "mode": self.mode,
            "state": self.state,
            "iteration": self.iteration,
            "event_type": self.event_type,
            "target_id": self.target_id,
            "local_point": deepcopy(self.local_point),
            "local_region": deepcopy(self.local_region),
            "screen_point": deepcopy(self.screen_point),
            "screen_region": deepcopy(self.screen_region),
            "raw_ocr_text": self.raw_ocr_text,
            "parsed_price": self.parsed_price,
            "parsed_quantity": self.parsed_quantity,
            "LastMaxPrice": self.last_max_price,
            "CurrentMaxPrice": self.current_max_price,
            "submission_attempted": self.submission_attempted,
            "confirmation_click_count": self.confirmation_click_count,
            "message": self.message,
            "result": self.result,
            "diagnostic_only": self.diagnostic_only,
            "real_action": self.real_action,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class LiveBuyResult:
    run_id: str
    mode: str
    final_state: LiveBuyState
    success: bool
    stop_reason: str
    iterations: int
    configured_reset_time: datetime | None
    monitoring_started_at: datetime | None
    reset_detected_at: datetime | None
    last_max_price: LivePriceRead | None
    current_max_price: LivePriceRead | None
    price_input: LivePriceRead | None
    order_row: LiveOrderRowRead | None
    success_quantity_less_than: int
    submission_guard: BuySubmissionGuard
    events: tuple[LiveBuyEvent, ...]
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "events", tuple(self.events))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "workflow": "buy",
            "mode": self.mode,
            "final_state": self.final_state.value,
            "success": self.success,
            "stop_reason": self.stop_reason,
            "iterations": self.iterations,
            "configured_reset_time": (
                self.configured_reset_time.isoformat() if self.configured_reset_time else None
            ),
            "monitoring_started_at": (
                self.monitoring_started_at.isoformat() if self.monitoring_started_at else None
            ),
            "reset_detected_at": self.reset_detected_at.isoformat() if self.reset_detected_at else None,
            "last_max_price": self.last_max_price.to_dict() if self.last_max_price else None,
            "current_max_price": self.current_max_price.to_dict() if self.current_max_price else None,
            "price_input": self.price_input.to_dict() if self.price_input else None,
            "order_row": self.order_row.to_dict() if self.order_row else None,
            "success_quantity_less_than": self.success_quantity_less_than,
            "submission_guard": self.submission_guard.to_dict(),
            "events": [event.to_dict() for event in self.events],
            "message": self.message,
            "metadata": deepcopy(self.metadata),
        }


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
