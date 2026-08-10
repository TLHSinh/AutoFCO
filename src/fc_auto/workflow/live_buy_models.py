from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from enum import StrEnum
import re
from typing import Any


class LiveBuyWorkflowError(RuntimeError):
    """Raised when a controlled live BUY run cannot continue safely."""


CONFIRM_SUBMIT_TOKEN = "CONFIRM_SINGLE_BUY"
TRUSTED_MAX_PRICE_CLICK_TOKEN = "TRUST_BUY_MAX_PRICE_CLICK"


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
    BUY_CLOSED = "BUY_CLOSED"
    TIMEOUT_OR_ROW_RELOAD_RECOVERY = "TIMEOUT_OR_ROW_RELOAD_RECOVERY"
    RESET_CANDIDATE_REJECTED = "RESET_CANDIDATE_REJECTED"
    RESET_DETECTED = "RESET_DETECTED"
    MONITOR_TEST_COMPLETED = "MONITOR_TEST_COMPLETED"
    MONITOR_TIMEOUT = "MONITOR_TIMEOUT"
    SELECTING_NEW_MAX_PRICE = "SELECTING_NEW_MAX_PRICE"
    WAITING_FOR_PRICE_INPUT = "WAITING_FOR_PRICE_INPUT"
    VERIFYING_PRICE_INPUT = "VERIFYING_PRICE_INPUT"
    RESET_PRICE_TEST_COMPLETED = "RESET_PRICE_TEST_COMPLETED"
    RESET_PRICE_TEST_FAILED = "RESET_PRICE_TEST_FAILED"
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
    RESET_PRICE_TEST = "reset-price-test"
    EXECUTE = "execute"


@dataclass(frozen=True, slots=True)
class LiveBuyTiming:
    after_row_select_ms: int = 1000
    buy_window_open_timeout_ms: int = 4000
    after_open_click_ms: int = 700
    after_cancel_click_ms: int = 60
    after_max_price_click_ms: int = 150
    after_confirm_click_ms: int = 150
    post_submit_reopen_delay_ms: int = 700
    post_submit_verify_timeout_ms: int = 4000
    post_submit_verify_poll_ms: int = 150
    order_row_ocr_retry_limit: int = 5
    order_row_ocr_retry_delay_ms: int = 150
    favorite_page_timeout_ms: int = 2000
    ocr_retry_delay_ms: int = 150
    price_input_verify_timeout_ms: int = 2500
    price_input_poll_ms: int = 100
    price_input_stable_reads: int = 1
    loop_delay_ms: int = 20
    max_monitor_seconds: int = 240
    max_iterations: int = 1000
    foreground_acquire_timeout_ms: int = 10000
    foreground_poll_ms: int = 100
    foreground_stable_ms: int = 300
    timeout_recovery_anchor_row_delay_ms: int = 300
    timeout_recovery_target_row_delay_ms: int | None = None

    def __post_init__(self) -> None:
        settle_fields = (
            "after_row_select_ms",
            "after_open_click_ms",
            "after_cancel_click_ms",
            "after_max_price_click_ms",
            "after_confirm_click_ms",
            "post_submit_reopen_delay_ms",
            "post_submit_verify_poll_ms",
            "order_row_ocr_retry_delay_ms",
            "ocr_retry_delay_ms",
            "timeout_recovery_anchor_row_delay_ms",
        )
        for name in settle_fields:
            value = getattr(self, name)
            if not _is_int(value) or value < 10:
                raise LiveBuyWorkflowError(f"{name} must be an integer >= 10 ms.")
        if not _is_int(self.loop_delay_ms) or self.loop_delay_ms < 0:
            raise LiveBuyWorkflowError("loop_delay_ms must be an integer >= 0 ms.")
        if self.timeout_recovery_target_row_delay_ms is not None:
            if (
                not _is_int(self.timeout_recovery_target_row_delay_ms)
                or self.timeout_recovery_target_row_delay_ms < 10
            ):
                raise LiveBuyWorkflowError("timeout_recovery_target_row_delay_ms must be an integer >= 10 ms.")
        for name in ("buy_window_open_timeout_ms", "favorite_page_timeout_ms"):
            value = getattr(self, name)
            if not _is_int(value) or value <= 0:
                raise LiveBuyWorkflowError(f"{name} must be a positive integer.")
        if not _is_int(self.post_submit_verify_timeout_ms) or self.post_submit_verify_timeout_ms <= 0:
            raise LiveBuyWorkflowError("post_submit_verify_timeout_ms must be a positive integer.")
        if not _is_int(self.order_row_ocr_retry_limit) or self.order_row_ocr_retry_limit < 1:
            raise LiveBuyWorkflowError("order_row_ocr_retry_limit must be an integer >= 1.")
        if not _is_int(self.max_monitor_seconds) or self.max_monitor_seconds < 0:
            raise LiveBuyWorkflowError("max_monitor_seconds must be an integer >= 0.")
        if not _is_int(self.price_input_verify_timeout_ms) or self.price_input_verify_timeout_ms <= 0:
            raise LiveBuyWorkflowError("price_input_verify_timeout_ms must be a positive integer.")
        if not _is_int(self.price_input_poll_ms) or self.price_input_poll_ms < 20:
            raise LiveBuyWorkflowError("price_input_poll_ms must be an integer >= 20 ms.")
        if not _is_int(self.price_input_stable_reads) or self.price_input_stable_reads <= 0:
            raise LiveBuyWorkflowError("price_input_stable_reads must be a positive integer.")
        if not _is_int(self.max_iterations) or self.max_iterations < 0:
            raise LiveBuyWorkflowError("max_iterations must be an integer >= 0.")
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
            "post_submit_reopen_delay_ms": self.post_submit_reopen_delay_ms,
            "post_submit_verify_timeout_ms": self.post_submit_verify_timeout_ms,
            "post_submit_verify_poll_ms": self.post_submit_verify_poll_ms,
            "order_row_ocr_retry_limit": self.order_row_ocr_retry_limit,
            "order_row_ocr_retry_delay_ms": self.order_row_ocr_retry_delay_ms,
            "favorite_page_timeout_ms": self.favorite_page_timeout_ms,
            "ocr_retry_delay_ms": self.ocr_retry_delay_ms,
            "price_input_verify_timeout_ms": self.price_input_verify_timeout_ms,
            "price_input_poll_ms": self.price_input_poll_ms,
            "price_input_stable_reads": self.price_input_stable_reads,
            "loop_delay_ms": self.loop_delay_ms,
            "max_monitor_seconds": self.max_monitor_seconds,
            "max_iterations": self.max_iterations,
            "foreground_acquire_timeout_ms": self.foreground_acquire_timeout_ms,
            "foreground_poll_ms": self.foreground_poll_ms,
            "foreground_stable_ms": self.foreground_stable_ms,
            "timeout_recovery_anchor_row_delay_ms": self.timeout_recovery_anchor_row_delay_ms,
            "timeout_recovery_target_row_delay_ms": self.timeout_recovery_target_row_delay_ms,
        }


@dataclass(frozen=True, slots=True)
class AdaptivePacingConfig:
    enabled: bool = False
    fast_iterations: int = 50
    slow_iterations: int = 10
    slowdown_percent: int = 300
    include_row_select: bool = False

    def __post_init__(self) -> None:
        for name in ("enabled", "include_row_select"):
            if not isinstance(getattr(self, name), bool):
                raise LiveBuyWorkflowError(f"adaptive pacing {name} must be a boolean.")
        if not _is_int(self.fast_iterations) or self.fast_iterations < 1:
            raise LiveBuyWorkflowError("adaptive_pacing_fast_iterations must be an integer >= 1.")
        if not _is_int(self.slow_iterations) or self.slow_iterations < 1:
            raise LiveBuyWorkflowError("adaptive_pacing_slow_iterations must be an integer >= 1.")
        if not _is_int(self.slowdown_percent) or self.slowdown_percent < 100:
            raise LiveBuyWorkflowError("adaptive_pacing_slowdown_percent must be an integer >= 100.")

    @property
    def multiplier(self) -> float:
        return self.slowdown_percent / 100.0

    def mode_for_iteration(self, iteration: int) -> str:
        if not self.enabled:
            return "fast"
        cycle = self.fast_iterations + self.slow_iterations
        position = (iteration - 1) % cycle
        return "fast" if position < self.fast_iterations else "slow"

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "fast_iterations": self.fast_iterations,
            "slow_iterations": self.slow_iterations,
            "slowdown_percent": self.slowdown_percent,
            "multiplier": self.multiplier,
            "include_row_select": self.include_row_select,
        }


@dataclass(frozen=True, slots=True)
class SubmitFastPathConfig:
    enabled: bool = False
    after_max_price_click_ms: int | None = None
    force_fast_timing: bool | None = None
    defer_noncritical_flush: bool | None = None
    precompute_static_prechecks: bool | None = None
    keep_confirm_button_ready: bool = True
    skip_confirm_button_ready: bool = False
    allow_readiness_skip_under_50ms: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise LiveBuyWorkflowError("submit_fast_path enabled must be a boolean.")
        for name in ("force_fast_timing", "defer_noncritical_flush", "precompute_static_prechecks"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, bool):
                raise LiveBuyWorkflowError(f"submit_fast_{name} must be a boolean when supplied.")
            if value is None:
                object.__setattr__(self, name, self.enabled)
        if not isinstance(self.keep_confirm_button_ready, bool):
            raise LiveBuyWorkflowError("submit_fast_keep_confirm_button_ready must be a boolean.")
        if not self.keep_confirm_button_ready:
            raise LiveBuyWorkflowError("submit_fast_keep_confirm_button_ready must remain enabled in T-106E.1.")
        if not isinstance(self.skip_confirm_button_ready, bool):
            raise LiveBuyWorkflowError("submit_fast_skip_confirm_button_ready must be a boolean.")
        if not isinstance(self.allow_readiness_skip_under_50ms, bool):
            raise LiveBuyWorkflowError("allow_submit_fast_readiness_skip_under_50ms must be a boolean.")
        if self.skip_confirm_button_ready and not self.enabled:
            raise LiveBuyWorkflowError("--submit-fast-skip-confirm-button-ready requires --submit-fast-path.")
        if self.after_max_price_click_ms is not None:
            if not _is_int(self.after_max_price_click_ms) or self.after_max_price_click_ms < 0:
                raise LiveBuyWorkflowError("submit_fast_after_max_price_click_ms must be an integer >= 0.")
            if (
                self.skip_confirm_button_ready
                and self.after_max_price_click_ms < 50
                and not self.allow_readiness_skip_under_50ms
            ):
                raise LiveBuyWorkflowError(
                    "submit-fast confirm readiness skip with after-max-price-click <50ms requires "
                    "--allow-submit-fast-readiness-skip-under-50ms"
                )

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "after_max_price_click_ms": self.after_max_price_click_ms,
            "force_fast_timing": self.force_fast_timing,
            "defer_noncritical_flush": self.defer_noncritical_flush,
            "precompute_static_prechecks": self.precompute_static_prechecks,
            "keep_confirm_button_ready": self.keep_confirm_button_ready,
            "skip_confirm_button_ready": self.skip_confirm_button_ready,
            "allow_readiness_skip_under_50ms": self.allow_readiness_skip_under_50ms,
        }


@dataclass(frozen=True, slots=True)
class TimeoutRecoveryConfig:
    policy: str = "abort"
    anchor_row_index: int = 1
    max_attempts: int = 20
    slow_iterations_after: int = 0
    row_reload_on_reset_candidate_rejected: bool = False

    def __post_init__(self) -> None:
        policy = str(self.policy).strip().lower()
        if policy not in {"abort", "favorite-row-reload"}:
            raise LiveBuyWorkflowError("timeout_recovery_policy must be abort or favorite-row-reload.")
        object.__setattr__(self, "policy", policy)
        if not _is_int(self.anchor_row_index) or self.anchor_row_index < 1:
            raise LiveBuyWorkflowError("timeout_recovery_anchor_row_index must be a positive integer.")
        if not _is_int(self.max_attempts) or self.max_attempts < 1:
            raise LiveBuyWorkflowError("timeout_recovery_max_attempts must be an integer >= 1.")
        if not _is_int(self.slow_iterations_after) or self.slow_iterations_after < 0:
            raise LiveBuyWorkflowError("timeout_recovery_slow_iterations_after must be an integer >= 0.")
        if not isinstance(self.row_reload_on_reset_candidate_rejected, bool):
            raise LiveBuyWorkflowError("row_reload_on_reset_candidate_rejected must be a boolean.")

    @property
    def enabled(self) -> bool:
        return self.policy == "favorite-row-reload"

    @property
    def anchor_target_id(self) -> str:
        return f"favorite.player_row_{self.anchor_row_index:02d}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy": self.policy,
            "anchor_row_index": self.anchor_row_index,
            "anchor_target_id": self.anchor_target_id,
            "max_attempts": self.max_attempts,
            "slow_iterations_after": self.slow_iterations_after,
            "row_reload_on_reset_candidate_rejected": self.row_reload_on_reset_candidate_rejected,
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
    trusted_max_price_click_token: str | None = None
    stop_on_reset: bool = True
    interactive_arm_confirmed: bool = False
    fixed_profile_path: str = "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json"
    profile_auto_detection: dict[str, Any] = field(default_factory=dict)
    selected_profile_context: dict[str, Any] = field(default_factory=dict)
    coordinate_mode: str = "physical"
    engine: str = "auto"
    digit_template_template_dir: str = "configs/ocr_digit_templates/fc_online_1920x1080_physical/v1"
    digit_template_shadow_enabled: bool = False
    max_price_ocr_source: str = "engine"
    digit_template_confidence_thresholds: dict[str, float] = field(default_factory=dict)
    digit_template_confidence_threshold_sources: dict[str, str] = field(default_factory=dict)
    reset_ratio_min: float | None = None
    reset_ratio_max: float | None = None
    reset_window_start: str | None = None
    reset_window_end: str | None = None
    favorite_page_ready_policy: str = "verify"
    timeout_recovery: TimeoutRecoveryConfig = field(default_factory=TimeoutRecoveryConfig)
    adaptive_pacing: AdaptivePacingConfig = field(default_factory=AdaptivePacingConfig)
    submit_fast_path: SubmitFastPathConfig = field(default_factory=SubmitFastPathConfig)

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
        source = str(self.max_price_ocr_source).strip().lower()
        if source not in {"engine", "digit-template"}:
            raise LiveBuyWorkflowError("max_price_ocr_source must be engine or digit-template.")
        if source == "digit-template" and mode not in {
            LiveBuyMode.MONITOR_TEST,
            LiveBuyMode.RESET_PRICE_TEST,
            LiveBuyMode.EXECUTE,
        }:
            raise LiveBuyWorkflowError(
                "Digit-template max-price decision OCR is allowed only in monitor-test, reset-price-test, and execute."
            )
        object.__setattr__(self, "max_price_ocr_source", source)
        supplied_reset_window = (self.reset_window_start is not None, self.reset_window_end is not None)
        if any(supplied_reset_window) and not all(supplied_reset_window):
            raise LiveBuyWorkflowError("reset_window_start and reset_window_end must be supplied together.")
        if self.reset_window_enabled and mode not in {
            LiveBuyMode.MONITOR_TEST,
            LiveBuyMode.RESET_PRICE_TEST,
            LiveBuyMode.EXECUTE,
        }:
            raise LiveBuyWorkflowError("Reset-window monitoring is supported only in monitor-test, reset-price-test, and execute.")
        if self.reset_window_enabled:
            start_display, _ = normalize_reset_window_time(
                self.reset_window_start or "",
                field_name="reset_window_start",
            )
            end_display, _ = normalize_reset_window_time(
                self.reset_window_end or "",
                field_name="reset_window_end",
            )
            object.__setattr__(self, "reset_window_start", start_display)
            object.__setattr__(self, "reset_window_end", end_display)
        policy = str(self.favorite_page_ready_policy).strip().lower()
        if policy not in {"verify", "delay-only"}:
            raise LiveBuyWorkflowError("favorite_page_ready_policy must be verify or delay-only.")
        object.__setattr__(self, "favorite_page_ready_policy", policy)
        if not isinstance(self.timing, LiveBuyTiming):
            raise LiveBuyWorkflowError("Live BUY timing configuration is required.")
        if not isinstance(self.timeout_recovery, TimeoutRecoveryConfig):
            raise LiveBuyWorkflowError("Live BUY timeout recovery configuration is required.")
        if not isinstance(self.adaptive_pacing, AdaptivePacingConfig):
            raise LiveBuyWorkflowError("Live BUY adaptive pacing configuration is required.")
        if not isinstance(self.submit_fast_path, SubmitFastPathConfig):
            raise LiveBuyWorkflowError("Live BUY submit-fast-path configuration is required.")
        if self.submit_fast_path.enabled and mode != LiveBuyMode.EXECUTE:
            raise LiveBuyWorkflowError("submit-fast-path is supported only in execute mode.")
        if self.submit_fast_path.skip_confirm_button_ready and mode != LiveBuyMode.EXECUTE:
            raise LiveBuyWorkflowError("--submit-fast-skip-confirm-button-ready is supported only in execute mode.")
        if self.submit_fast_path.skip_confirm_button_ready:
            submit_fast_wait_ms = (
                self.submit_fast_path.after_max_price_click_ms
                if self.submit_fast_path.after_max_price_click_ms is not None
                else self.timing.after_max_price_click_ms
            )
            if submit_fast_wait_ms < 50 and not self.submit_fast_path.allow_readiness_skip_under_50ms:
                raise LiveBuyWorkflowError(
                    "submit-fast confirm readiness skip with after-max-price-click <50ms requires "
                    "--allow-submit-fast-readiness-skip-under-50ms"
                )
        if not self.reset_window_enabled:
            if self.timing.max_iterations <= 0:
                raise LiveBuyWorkflowError("max_iterations must be positive unless reset-window mode is enabled.")
            if self.timing.max_monitor_seconds <= 0:
                raise LiveBuyWorkflowError("max_monitor_seconds must be positive unless reset-window mode is enabled.")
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
        if not isinstance(self.digit_template_template_dir, str) or not self.digit_template_template_dir.strip():
            raise LiveBuyWorkflowError("digit_template_template_dir must be a non-empty string.")
        object.__setattr__(
            self,
            "digit_template_confidence_thresholds",
            _validate_digit_template_threshold_map(self.digit_template_confidence_thresholds),
        )
        if not isinstance(self.digit_template_confidence_threshold_sources, dict):
            raise LiveBuyWorkflowError("digit_template_confidence_threshold_sources must be a dictionary.")
        object.__setattr__(
            self,
            "digit_template_confidence_threshold_sources",
            {
                str(target): str(source)
                for target, source in self.digit_template_confidence_threshold_sources.items()
            },
        )
        if not isinstance(self.profile_auto_detection, dict):
            raise LiveBuyWorkflowError("profile_auto_detection metadata must be a dictionary.")
        object.__setattr__(self, "profile_auto_detection", deepcopy(self.profile_auto_detection))
        if not isinstance(self.selected_profile_context, dict):
            raise LiveBuyWorkflowError("selected_profile_context metadata must be a dictionary.")
        object.__setattr__(self, "selected_profile_context", deepcopy(self.selected_profile_context))
        for name in ("enable_real_actions", "allow_submit_buy", "interactive_arm_confirmed"):
            if not isinstance(getattr(self, name), bool):
                raise LiveBuyWorkflowError(f"{name} must be a boolean.")
        if not isinstance(self.stop_on_reset, bool):
            raise LiveBuyWorkflowError("stop_on_reset must be a boolean.")
        ratio_min = _optional_float(self.reset_ratio_min)
        ratio_max = _optional_float(self.reset_ratio_max)
        if (ratio_min is None) != (ratio_max is None):
            raise LiveBuyWorkflowError("reset_ratio_min and reset_ratio_max must be supplied together.")
        if ratio_min is not None and ratio_max is not None:
            if ratio_min <= 0 or ratio_max <= 0:
                raise LiveBuyWorkflowError("reset ratio bounds must be positive.")
            if ratio_min > ratio_max:
                raise LiveBuyWorkflowError("reset_ratio_min must be <= reset_ratio_max.")
        object.__setattr__(self, "reset_ratio_min", ratio_min)
        object.__setattr__(self, "reset_ratio_max", ratio_max)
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
            and self.confirm_submit_token == CONFIRM_SUBMIT_TOKEN
            and self.interactive_arm_confirmed
        )

    @property
    def trusted_max_price_click_token_valid(self) -> bool:
        return self.trusted_max_price_click_token == TRUSTED_MAX_PRICE_CLICK_TOKEN

    @property
    def trusted_max_price_click_permission(self) -> bool:
        return (
            self.mode == LiveBuyMode.EXECUTE
            and self.enable_real_actions
            and self.interactive_arm_confirmed
            and self.trusted_max_price_click_token_valid
        )

    @property
    def reset_window_enabled(self) -> bool:
        return self.reset_window_start is not None and self.reset_window_end is not None

    @property
    def reset_window_start_seconds(self) -> int | None:
        if self.reset_window_start is None:
            return None
        return normalize_reset_window_time(self.reset_window_start, field_name="reset_window_start")[1]

    @property
    def reset_window_end_seconds(self) -> int | None:
        if self.reset_window_end is None:
            return None
        return normalize_reset_window_time(self.reset_window_end, field_name="reset_window_end")[1]

    @property
    def approved_profile_width(self) -> int | None:
        value = self.selected_profile_context.get("physical_client_width")
        return int(value) if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None

    @property
    def approved_profile_height(self) -> int | None:
        value = self.selected_profile_context.get("physical_client_height")
        return int(value) if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None

    def digit_template_confidence_threshold_for(self, target_id: str) -> float | None:
        return self.digit_template_confidence_thresholds.get(str(target_id))

    def digit_template_confidence_threshold_source_for(self, target_id: str) -> str | None:
        return self.digit_template_confidence_threshold_sources.get(str(target_id))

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
            "confirm_submit_token_valid": self.confirm_submit_token == CONFIRM_SUBMIT_TOKEN,
            "trusted_max_price_click_token_present": bool(self.trusted_max_price_click_token),
            "trusted_max_price_click_token_valid": self.trusted_max_price_click_token_valid,
            "trusted_max_price_click_permission": self.trusted_max_price_click_permission,
            "stop_on_reset": self.stop_on_reset,
            "interactive_arm_confirmed": self.interactive_arm_confirmed,
            "submit_permission": self.submit_permission,
            "fixed_profile_path": self.fixed_profile_path,
            "profile_auto_detection": deepcopy(self.profile_auto_detection),
            "selected_profile_context": deepcopy(self.selected_profile_context),
            "coordinate_mode": self.coordinate_mode,
            "engine": self.engine,
            "digit_template_template_dir": self.digit_template_template_dir,
            "digit_template_shadow_enabled": self.digit_template_shadow_enabled,
            "max_price_ocr_source": self.max_price_ocr_source,
            "digit_template_confidence_thresholds": deepcopy(self.digit_template_confidence_thresholds),
            "digit_template_confidence_threshold_sources": deepcopy(
                self.digit_template_confidence_threshold_sources
            ),
            "reset_ratio_min": self.reset_ratio_min,
            "reset_ratio_max": self.reset_ratio_max,
            "reset_window_start": self.reset_window_start,
            "reset_window_end": self.reset_window_end,
            "reset_window_enabled": self.reset_window_enabled,
            "reset_window_active": self.reset_window_enabled,
            "reset_window_start_seconds": self.reset_window_start_seconds,
            "reset_window_end_seconds": self.reset_window_end_seconds,
            "max_iterations_user_value": self.timing.max_iterations,
            "iteration_cap_enabled": self.timing.max_iterations > 0,
            "max_monitor_seconds_user_value": self.timing.max_monitor_seconds,
            "monitor_seconds_cap_enabled": self.timing.max_monitor_seconds > 0,
            "favorite_page_ready_policy": self.favorite_page_ready_policy,
            "timeout_recovery": self.timeout_recovery.to_dict(),
            "adaptive_pacing": self.adaptive_pacing.to_dict(),
            "submit_fast_path": self.submit_fast_path.to_dict(),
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
    crop_frame: Any | None = field(default=None, repr=False, compare=False)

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


@dataclass(slots=True)
class ResetPriceSelectionGuard:
    armed_run_id: str
    selection_attempted: bool = False
    selection_click_count: int = 0
    selection_clicked_at: datetime | None = None
    selected_price: int | None = None
    target_id: str | None = None

    def prepare_selection(self, *, target_id: str, price_base_value: int) -> None:
        if self.selection_attempted or self.selection_click_count != 0:
            raise LiveBuyWorkflowError("A reset-price selection has already been attempted for this run.")
        if not _is_int(price_base_value) or price_base_value <= 0:
            raise LiveBuyWorkflowError("Reset selection price must be positive.")
        self.selection_attempted = True
        self.target_id = target_id
        self.selected_price = price_base_value

    def record_selection_clicked(self, timestamp: datetime) -> None:
        if not self.selection_attempted:
            raise LiveBuyWorkflowError("Reset-price selection intent must be recorded before clicking.")
        if self.selection_click_count != 0:
            raise LiveBuyWorkflowError("A second reset-price selection click is forbidden.")
        self.selection_click_count = 1
        self.selection_clicked_at = timestamp

    def assert_no_second_selection(self) -> None:
        if self.selection_attempted or self.selection_click_count >= 1:
            raise LiveBuyWorkflowError("A second reset-price selection request is forbidden.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "armed_run_id": self.armed_run_id,
            "selection_attempted": self.selection_attempted,
            "selection_click_count": self.selection_click_count,
            "selection_clicked_at": (
                self.selection_clicked_at.isoformat() if self.selection_clicked_at else None
            ),
            "selected_price": self.selected_price,
            "target_id": self.target_id,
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
    reset_price_selection_guard: ResetPriceSelectionGuard | None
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
            "reset_price_selection_guard": (
                self.reset_price_selection_guard.to_dict()
                if self.reset_price_selection_guard
                else None
            ),
            "events": [event.to_dict() for event in self.events],
            "message": self.message,
            "metadata": deepcopy(self.metadata),
        }


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _optional_float(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise LiveBuyWorkflowError("reset ratio bounds must be numbers.")
    if isinstance(value, (int, float)):
        return float(value)
    raise LiveBuyWorkflowError("reset ratio bounds must be numbers.")


def _validate_digit_template_threshold_map(value: object) -> dict[str, float]:
    if not isinstance(value, dict):
        raise LiveBuyWorkflowError("digit_template_confidence_thresholds must be a dictionary.")
    parsed: dict[str, float] = {}
    for raw_target, raw_threshold in value.items():
        target = str(raw_target).strip()
        if not target:
            raise LiveBuyWorkflowError("digit-template confidence threshold target_id cannot be empty.")
        if isinstance(raw_threshold, bool) or not isinstance(raw_threshold, (int, float)):
            raise LiveBuyWorkflowError(f"digit-template confidence threshold for {target} must be numeric.")
        threshold = float(raw_threshold)
        if threshold < 0.50 or threshold > 1.00:
            raise LiveBuyWorkflowError(
                f"digit-template confidence threshold for {target} must be between 0.50 and 1.00."
            )
        parsed[target] = threshold
    return parsed


def normalize_reset_window_time(value: str, *, field_name: str) -> tuple[str, int]:
    match = re.fullmatch(r"(\d{2}):(\d{2})(?::(\d{2}))?", value)
    if match is None:
        raise LiveBuyWorkflowError(f"{field_name} must use HH:MM:SS format; HH:MM is accepted as HH:MM:00.")
    hour = int(match.group(1))
    minute = int(match.group(2))
    second = int(match.group(3) or "0")
    if hour > 23:
        raise LiveBuyWorkflowError(f"{field_name} hour must be between 00 and 23.")
    if minute > 59:
        raise LiveBuyWorkflowError(f"{field_name} minute must be between 00 and 59.")
    if second > 59:
        raise LiveBuyWorkflowError(f"{field_name} second must be between 00 and 59.")
    normalized = f"{hour:02d}:{minute:02d}:{second:02d}"
    return normalized, hour * 3600 + minute * 60 + second
