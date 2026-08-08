from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, TextIO

from fc_auto.workflow.live_buy_models import (
    LiveBuyWorkflowError,
    LivePriceRead,
    normalize_reset_window_time,
)


_PROTECTED_PATH_PARTS = {"assets", "configs", "src", "tests", "templates"}


@dataclass(frozen=True, slots=True)
class BuyMaxPriceReadRecord:
    record_type: str
    timestamp: datetime
    monotonic_timestamp: float
    run_id: str
    iteration: int
    raw_price: str | None = None
    price_b_value: int | None = None
    price_base_value: int | None = None
    last_raw_price: str | None = None
    last_base_value: int | None = None
    read_sequence: int | None = None
    elapsed_monitor_ms: int | None = None
    comparison_result: str | None = None
    confidence: float | None = None
    preprocess_mode: str | None = None
    ocr_config: str | None = None
    source: str | None = None
    fresh_capture_timestamp: str | None = None
    submission_attempted: bool = False
    confirmation_click_count: int = 0
    polling_attempt: int | None = None
    failure_reason: str | None = None
    expected_base_value: int | None = None
    price_input_raw: str | None = None
    price_input_base_value: int | None = None
    price_input_matches: bool | None = None
    selection_attempted: bool = False
    selection_click_count: int = 0
    max_price_ocr_source: str | None = None
    decision_text: str | None = None
    decision_base_value: int | None = None
    decision_valid: bool | None = None
    decision_failure_reason: str | None = None
    digit_template_text: str | None = None
    digit_template_base_value: int | None = None
    digit_template_valid: bool | None = None
    digit_template_confidence: float | None = None
    source_ocr_text: str | None = None
    source_ocr_base_value: int | None = None
    source_digit_agreement: bool | None = None
    reset_ratio: float | None = None
    reset_ratio_min: float | None = None
    reset_ratio_max: float | None = None
    reset_candidate_valid: bool | None = None
    reset_candidate_reject_reason: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_type": self.record_type,
            "timestamp": self.timestamp.isoformat(),
            "monotonic_timestamp": self.monotonic_timestamp,
            "run_id": self.run_id,
            "iteration": self.iteration,
            "raw_price": self.raw_price,
            "price_b_value": self.price_b_value,
            "price_base_value": self.price_base_value,
            "last_raw_price": self.last_raw_price,
            "last_base_value": self.last_base_value,
            "read_sequence": self.read_sequence,
            "elapsed_monitor_ms": self.elapsed_monitor_ms,
            "comparison_result": self.comparison_result,
            "confidence": self.confidence,
            "preprocess_mode": self.preprocess_mode,
            "ocr_config": self.ocr_config,
            "source": self.source,
            "fresh_capture_timestamp": self.fresh_capture_timestamp,
            "submission_attempted": self.submission_attempted,
            "confirmation_click_count": self.confirmation_click_count,
            "polling_attempt": self.polling_attempt,
            "failure_reason": self.failure_reason,
            "expected_base_value": self.expected_base_value,
            "price_input_raw": self.price_input_raw,
            "price_input_base_value": self.price_input_base_value,
            "price_input_matches": self.price_input_matches,
            "selection_attempted": self.selection_attempted,
            "selection_click_count": self.selection_click_count,
            "max_price_ocr_source": self.max_price_ocr_source,
            "decision_text": self.decision_text,
            "decision_base_value": self.decision_base_value,
            "decision_valid": self.decision_valid,
            "decision_failure_reason": self.decision_failure_reason,
            "digit_template_text": self.digit_template_text,
            "digit_template_base_value": self.digit_template_base_value,
            "digit_template_valid": self.digit_template_valid,
            "digit_template_confidence": self.digit_template_confidence,
            "source_ocr_text": self.source_ocr_text,
            "source_ocr_base_value": self.source_ocr_base_value,
            "source_digit_agreement": self.source_digit_agreement,
            "reset_ratio": self.reset_ratio,
            "reset_ratio_min": self.reset_ratio_min,
            "reset_ratio_max": self.reset_ratio_max,
            "reset_candidate_valid": self.reset_candidate_valid,
            "reset_candidate_reject_reason": self.reset_candidate_reject_reason,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class BuyPriceReadSummary:
    run_id: str
    mode: str
    favorite_row: str
    workflow_started_at: datetime
    workflow_stopped_at: datetime
    monitoring_started_at: datetime | None
    baseline_raw: str | None
    baseline_base_value: int | None
    total_current_price_reads: int
    total_failed_ocr_attempts: int
    last_current_raw: str | None
    last_current_base_value: int | None
    reset_detected: bool
    reset_detected_at: datetime | None
    reset_iteration: int | None
    final_result: str
    submission_attempted: bool
    confirmation_click_count: int
    reset_price_selection_attempted: bool = False
    reset_price_selection_click_count: int = 0
    price_input_raw: str | None = None
    price_input_base_value: int | None = None
    price_input_matches: bool | None = None
    reset_window_start: str | None = None
    reset_window_end: str | None = None
    reset_window_active: bool = False
    reset_window_expired: bool = False
    stop_reason: str | None = None
    favorite_page_ready_policy: str = "verify"
    after_cancel_click_ms: int | None = None
    max_price_ocr_source: str | None = None
    max_iterations_user_value: int | None = None
    iteration_cap_enabled: bool | None = None
    max_monitor_seconds_user_value: int | None = None
    monitor_seconds_cap_enabled: bool | None = None
    total_iterations: int | None = None
    total_price_reads: int | None = None
    reset_ratio: float | None = None
    reset_ratio_min: float | None = None
    reset_ratio_max: float | None = None
    reset_candidate_valid: bool | None = None
    reset_candidate_reject_reason: str | None = None
    selected_price_raw: str | None = None
    selected_price_base_value: int | None = None
    max_price_click_count: int = 0
    buy_confirm_clicked: bool = False
    post_submit_verification_attempted: bool = False
    order_row_text: str | None = None
    order_row_price_base_value: int | None = None
    order_row_quantity: int | None = None
    success_quantity_less_than: int | None = None
    final_verification_result: str | None = None
    timeout_recovery_policy: str | None = None
    timeout_recovery_count: int = 0
    timeout_recovery_max_attempts: int | None = None
    timeout_recovery_anchor_row: str | None = None
    timeout_recovery_target_row: str | None = None
    timeout_recovery_anchor_row_delay_ms: int | None = None
    timeout_recovery_target_row_delay_ms: int | None = None
    cancel_suppressed_count: int = 0
    blind_cancel_prevented: bool = False
    last_timeout_recovery_reason: str | None = None
    adaptive_pacing_enabled: bool = False
    adaptive_pacing_fast_iterations: int | None = None
    adaptive_pacing_slow_iterations: int | None = None
    adaptive_pacing_slowdown_percent: int | None = None
    adaptive_pacing_multiplier: float | None = None
    adaptive_pacing_current_mode: str | None = None
    adaptive_pacing_slow_iteration_count: int = 0
    adaptive_pacing_fast_iteration_count: int = 0
    rejected_reset_recovery_count: int = 0
    last_reset_candidate_reject_reason: str | None = None
    row_reload_on_reset_candidate_rejected: bool = False
    reset_candidate_validated_at: datetime | None = None
    max_price_click_intent_at: datetime | None = None
    max_price_clicked_at: datetime | None = None
    submission_precheck_passed_at: datetime | None = None
    submission_intent_recorded_at: datetime | None = None
    buy_confirm_clicked_at: datetime | None = None
    order_row_read_started_at: datetime | None = None
    order_row_parsed_at: datetime | None = None
    final_verification_at: datetime | None = None
    ms_reset_detected_to_max_price_click: int | None = None
    ms_reset_detected_to_buy_confirm_click: int | None = None
    ms_reset_detected_to_order_row_read_started: int | None = None
    ms_reset_detected_to_order_row_parsed: int | None = None
    ms_reset_detected_to_final_verification: int | None = None
    ms_max_price_click_to_buy_confirm_click: int | None = None
    ms_buy_confirm_click_to_order_row_parsed: int | None = None
    submit_fast_path_enabled: bool = False
    submit_fast_after_max_price_click_ms: int | None = None
    submit_fast_force_fast_timing: bool | None = None
    submit_fast_deferred_flush_enabled: bool | None = None
    submit_fast_skip_confirm_button_ready: bool = False
    submit_fast_confirm_button_ready_skipped: bool = False
    submit_fast_confirm_button_ready_skipped_at: datetime | None = None
    submit_fast_readiness_skip_under_50ms_acknowledged: bool | None = None
    submit_fast_static_precheck_ready_at: datetime | None = None
    submit_fast_path_started_at: datetime | None = None
    submit_fast_max_price_click_requested_at: datetime | None = None
    submit_fast_max_price_click_executed_at: datetime | None = None
    submit_fast_after_max_price_wait_started_at: datetime | None = None
    submit_fast_after_max_price_wait_completed_at: datetime | None = None
    submit_fast_dynamic_precheck_started_at: datetime | None = None
    submit_fast_confirm_button_ready_started_at: datetime | None = None
    submit_fast_confirm_button_ready_passed_at: datetime | None = None
    submit_fast_confirm_resolve_started_at: datetime | None = None
    submit_fast_confirm_resolve_completed_at: datetime | None = None
    submit_fast_submission_intent_started_at: datetime | None = None
    submit_fast_submission_intent_recorded_at: datetime | None = None
    submit_fast_pre_confirm_flush_started_at: datetime | None = None
    submit_fast_pre_confirm_flush_completed_at: datetime | None = None
    submit_fast_confirm_click_requested_at: datetime | None = None
    submit_fast_confirm_clicked_at: datetime | None = None
    submit_fast_deferred_flush_started_at: datetime | None = None
    submit_fast_deferred_flush_completed_at: datetime | None = None
    ms_reset_detected_to_submit_fast_path_started: int | None = None
    ms_reset_detected_to_submit_fast_max_price_click_executed: int | None = None
    ms_submit_fast_max_price_click_to_wait_completed: int | None = None
    ms_submit_fast_wait_completed_to_dynamic_precheck_started: int | None = None
    ms_submit_fast_dynamic_precheck_duration: int | None = None
    ms_submit_fast_confirm_button_ready_duration: int | None = None
    ms_submit_fast_confirm_resolve_duration: int | None = None
    ms_submit_fast_submission_intent_duration: int | None = None
    ms_submit_fast_pre_confirm_flush_duration: int | None = None
    ms_submit_fast_confirm_click_duration: int | None = None
    ms_submit_fast_max_price_click_to_confirm_clicked: int | None = None
    ms_submit_fast_reset_detected_to_confirm_clicked: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "mode": self.mode,
            "favorite_row": self.favorite_row,
            "workflow_started_at": self.workflow_started_at.isoformat(),
            "workflow_stopped_at": self.workflow_stopped_at.isoformat(),
            "monitoring_started_at": (
                self.monitoring_started_at.isoformat() if self.monitoring_started_at else None
            ),
            "baseline_raw": self.baseline_raw,
            "baseline_base_value": self.baseline_base_value,
            "total_current_price_reads": self.total_current_price_reads,
            "total_failed_ocr_attempts": self.total_failed_ocr_attempts,
            "last_current_raw": self.last_current_raw,
            "last_current_base_value": self.last_current_base_value,
            "reset_detected": self.reset_detected,
            "reset_detected_at": self.reset_detected_at.isoformat() if self.reset_detected_at else None,
            "reset_iteration": self.reset_iteration,
            "final_result": self.final_result,
            "submission_attempted": self.submission_attempted,
            "confirmation_click_count": self.confirmation_click_count,
            "reset_price_selection_attempted": self.reset_price_selection_attempted,
            "reset_price_selection_click_count": self.reset_price_selection_click_count,
            "price_input_raw": self.price_input_raw,
            "price_input_base_value": self.price_input_base_value,
            "price_input_matches": self.price_input_matches,
            "reset_window_start": self.reset_window_start,
            "reset_window_end": self.reset_window_end,
            "reset_window_active": self.reset_window_active,
            "reset_window_expired": self.reset_window_expired,
            "stop_reason": self.stop_reason,
            "favorite_page_ready_policy": self.favorite_page_ready_policy,
            "after_cancel_click_ms": self.after_cancel_click_ms,
            "max_price_ocr_source": self.max_price_ocr_source,
            "max_iterations_user_value": self.max_iterations_user_value,
            "iteration_cap_enabled": self.iteration_cap_enabled,
            "max_monitor_seconds_user_value": self.max_monitor_seconds_user_value,
            "monitor_seconds_cap_enabled": self.monitor_seconds_cap_enabled,
            "total_iterations": self.total_iterations,
            "total_price_reads": self.total_price_reads,
            "reset_ratio": self.reset_ratio,
            "reset_ratio_min": self.reset_ratio_min,
            "reset_ratio_max": self.reset_ratio_max,
            "reset_candidate_valid": self.reset_candidate_valid,
            "reset_candidate_reject_reason": self.reset_candidate_reject_reason,
            "selected_price_raw": self.selected_price_raw,
            "selected_price_base_value": self.selected_price_base_value,
            "max_price_click_count": self.max_price_click_count,
            "buy_confirm_clicked": self.buy_confirm_clicked,
            "post_submit_verification_attempted": self.post_submit_verification_attempted,
            "order_row_text": self.order_row_text,
            "order_row_price_base_value": self.order_row_price_base_value,
            "order_row_quantity": self.order_row_quantity,
            "success_quantity_less_than": self.success_quantity_less_than,
            "final_verification_result": self.final_verification_result,
            "timeout_recovery_policy": self.timeout_recovery_policy,
            "timeout_recovery_count": self.timeout_recovery_count,
            "timeout_recovery_max_attempts": self.timeout_recovery_max_attempts,
            "timeout_recovery_anchor_row": self.timeout_recovery_anchor_row,
            "timeout_recovery_target_row": self.timeout_recovery_target_row,
            "timeout_recovery_anchor_row_delay_ms": self.timeout_recovery_anchor_row_delay_ms,
            "timeout_recovery_target_row_delay_ms": self.timeout_recovery_target_row_delay_ms,
            "cancel_suppressed_count": self.cancel_suppressed_count,
            "blind_cancel_prevented": self.blind_cancel_prevented,
            "last_timeout_recovery_reason": self.last_timeout_recovery_reason,
            "adaptive_pacing_enabled": self.adaptive_pacing_enabled,
            "adaptive_pacing_fast_iterations": self.adaptive_pacing_fast_iterations,
            "adaptive_pacing_slow_iterations": self.adaptive_pacing_slow_iterations,
            "adaptive_pacing_slowdown_percent": self.adaptive_pacing_slowdown_percent,
            "adaptive_pacing_multiplier": self.adaptive_pacing_multiplier,
            "adaptive_pacing_current_mode": self.adaptive_pacing_current_mode,
            "adaptive_pacing_slow_iteration_count": self.adaptive_pacing_slow_iteration_count,
            "adaptive_pacing_fast_iteration_count": self.adaptive_pacing_fast_iteration_count,
            "rejected_reset_recovery_count": self.rejected_reset_recovery_count,
            "last_reset_candidate_reject_reason": self.last_reset_candidate_reject_reason,
            "row_reload_on_reset_candidate_rejected": self.row_reload_on_reset_candidate_rejected,
            "reset_candidate_validated_at": (
                self.reset_candidate_validated_at.isoformat() if self.reset_candidate_validated_at else None
            ),
            "max_price_click_intent_at": (
                self.max_price_click_intent_at.isoformat() if self.max_price_click_intent_at else None
            ),
            "max_price_clicked_at": self.max_price_clicked_at.isoformat() if self.max_price_clicked_at else None,
            "submission_precheck_passed_at": (
                self.submission_precheck_passed_at.isoformat() if self.submission_precheck_passed_at else None
            ),
            "submission_intent_recorded_at": (
                self.submission_intent_recorded_at.isoformat() if self.submission_intent_recorded_at else None
            ),
            "buy_confirm_clicked_at": (
                self.buy_confirm_clicked_at.isoformat() if self.buy_confirm_clicked_at else None
            ),
            "order_row_read_started_at": (
                self.order_row_read_started_at.isoformat() if self.order_row_read_started_at else None
            ),
            "order_row_parsed_at": self.order_row_parsed_at.isoformat() if self.order_row_parsed_at else None,
            "final_verification_at": (
                self.final_verification_at.isoformat() if self.final_verification_at else None
            ),
            "ms_reset_detected_to_max_price_click": self.ms_reset_detected_to_max_price_click,
            "ms_reset_detected_to_buy_confirm_click": self.ms_reset_detected_to_buy_confirm_click,
            "ms_reset_detected_to_order_row_read_started": self.ms_reset_detected_to_order_row_read_started,
            "ms_reset_detected_to_order_row_parsed": self.ms_reset_detected_to_order_row_parsed,
            "ms_reset_detected_to_final_verification": self.ms_reset_detected_to_final_verification,
            "ms_max_price_click_to_buy_confirm_click": self.ms_max_price_click_to_buy_confirm_click,
            "ms_buy_confirm_click_to_order_row_parsed": self.ms_buy_confirm_click_to_order_row_parsed,
            "submit_fast_path_enabled": self.submit_fast_path_enabled,
            "submit_fast_after_max_price_click_ms": self.submit_fast_after_max_price_click_ms,
            "submit_fast_force_fast_timing": self.submit_fast_force_fast_timing,
            "submit_fast_deferred_flush_enabled": self.submit_fast_deferred_flush_enabled,
            "submit_fast_skip_confirm_button_ready": self.submit_fast_skip_confirm_button_ready,
            "submit_fast_confirm_button_ready_skipped": self.submit_fast_confirm_button_ready_skipped,
            "submit_fast_confirm_button_ready_skipped_at": (
                self.submit_fast_confirm_button_ready_skipped_at.isoformat()
                if self.submit_fast_confirm_button_ready_skipped_at
                else None
            ),
            "submit_fast_readiness_skip_under_50ms_acknowledged": (
                self.submit_fast_readiness_skip_under_50ms_acknowledged
            ),
            "submit_fast_static_precheck_ready_at": (
                self.submit_fast_static_precheck_ready_at.isoformat()
                if self.submit_fast_static_precheck_ready_at
                else None
            ),
            "submit_fast_path_started_at": (
                self.submit_fast_path_started_at.isoformat() if self.submit_fast_path_started_at else None
            ),
            "submit_fast_max_price_click_requested_at": (
                self.submit_fast_max_price_click_requested_at.isoformat()
                if self.submit_fast_max_price_click_requested_at
                else None
            ),
            "submit_fast_max_price_click_executed_at": (
                self.submit_fast_max_price_click_executed_at.isoformat()
                if self.submit_fast_max_price_click_executed_at
                else None
            ),
            "submit_fast_after_max_price_wait_started_at": (
                self.submit_fast_after_max_price_wait_started_at.isoformat()
                if self.submit_fast_after_max_price_wait_started_at
                else None
            ),
            "submit_fast_after_max_price_wait_completed_at": (
                self.submit_fast_after_max_price_wait_completed_at.isoformat()
                if self.submit_fast_after_max_price_wait_completed_at
                else None
            ),
            "submit_fast_dynamic_precheck_started_at": (
                self.submit_fast_dynamic_precheck_started_at.isoformat()
                if self.submit_fast_dynamic_precheck_started_at
                else None
            ),
            "submit_fast_confirm_button_ready_started_at": (
                self.submit_fast_confirm_button_ready_started_at.isoformat()
                if self.submit_fast_confirm_button_ready_started_at
                else None
            ),
            "submit_fast_confirm_button_ready_passed_at": (
                self.submit_fast_confirm_button_ready_passed_at.isoformat()
                if self.submit_fast_confirm_button_ready_passed_at
                else None
            ),
            "submit_fast_confirm_resolve_started_at": (
                self.submit_fast_confirm_resolve_started_at.isoformat()
                if self.submit_fast_confirm_resolve_started_at
                else None
            ),
            "submit_fast_confirm_resolve_completed_at": (
                self.submit_fast_confirm_resolve_completed_at.isoformat()
                if self.submit_fast_confirm_resolve_completed_at
                else None
            ),
            "submit_fast_submission_intent_started_at": (
                self.submit_fast_submission_intent_started_at.isoformat()
                if self.submit_fast_submission_intent_started_at
                else None
            ),
            "submit_fast_submission_intent_recorded_at": (
                self.submit_fast_submission_intent_recorded_at.isoformat()
                if self.submit_fast_submission_intent_recorded_at
                else None
            ),
            "submit_fast_pre_confirm_flush_started_at": (
                self.submit_fast_pre_confirm_flush_started_at.isoformat()
                if self.submit_fast_pre_confirm_flush_started_at
                else None
            ),
            "submit_fast_pre_confirm_flush_completed_at": (
                self.submit_fast_pre_confirm_flush_completed_at.isoformat()
                if self.submit_fast_pre_confirm_flush_completed_at
                else None
            ),
            "submit_fast_confirm_click_requested_at": (
                self.submit_fast_confirm_click_requested_at.isoformat()
                if self.submit_fast_confirm_click_requested_at
                else None
            ),
            "submit_fast_confirm_clicked_at": (
                self.submit_fast_confirm_clicked_at.isoformat() if self.submit_fast_confirm_clicked_at else None
            ),
            "submit_fast_deferred_flush_started_at": (
                self.submit_fast_deferred_flush_started_at.isoformat()
                if self.submit_fast_deferred_flush_started_at
                else None
            ),
            "submit_fast_deferred_flush_completed_at": (
                self.submit_fast_deferred_flush_completed_at.isoformat()
                if self.submit_fast_deferred_flush_completed_at
                else None
            ),
            "ms_reset_detected_to_submit_fast_path_started": self.ms_reset_detected_to_submit_fast_path_started,
            "ms_reset_detected_to_submit_fast_max_price_click_executed": self.ms_reset_detected_to_submit_fast_max_price_click_executed,
            "ms_submit_fast_max_price_click_to_wait_completed": self.ms_submit_fast_max_price_click_to_wait_completed,
            "ms_submit_fast_wait_completed_to_dynamic_precheck_started": self.ms_submit_fast_wait_completed_to_dynamic_precheck_started,
            "ms_submit_fast_dynamic_precheck_duration": self.ms_submit_fast_dynamic_precheck_duration,
            "ms_submit_fast_confirm_button_ready_duration": self.ms_submit_fast_confirm_button_ready_duration,
            "ms_submit_fast_confirm_resolve_duration": self.ms_submit_fast_confirm_resolve_duration,
            "ms_submit_fast_submission_intent_duration": self.ms_submit_fast_submission_intent_duration,
            "ms_submit_fast_pre_confirm_flush_duration": self.ms_submit_fast_pre_confirm_flush_duration,
            "ms_submit_fast_confirm_click_duration": self.ms_submit_fast_confirm_click_duration,
            "ms_submit_fast_max_price_click_to_confirm_clicked": self.ms_submit_fast_max_price_click_to_confirm_clicked,
            "ms_submit_fast_reset_detected_to_confirm_clicked": self.ms_submit_fast_reset_detected_to_confirm_clicked,
        }


class BuyPriceReadJournal:
    def __init__(
        self,
        *,
        run_id: str,
        mode: str,
        favorite_row: str,
        workflow_started_at: datetime,
        clock: Callable[[], datetime],
        monotonic: Callable[[], float],
        log_path: Path | None = None,
        console_output: Callable[[str], None] | None = None,
        include_failed_price_reads: bool = False,
        reset_window_start: str | None = None,
        reset_window_end: str | None = None,
        favorite_page_ready_policy: str = "verify",
        after_cancel_click_ms: int | None = None,
        max_price_ocr_source: str | None = None,
        max_iterations_user_value: int | None = None,
        max_monitor_seconds_user_value: int | None = None,
    ) -> None:
        self.run_id = run_id
        self.mode = mode
        self.favorite_row = favorite_row
        self.workflow_started_at = workflow_started_at
        self.clock = clock
        self.monotonic = monotonic
        self.console_output = console_output
        self.include_failed_price_reads = include_failed_price_reads
        self.reset_window_start = (
            normalize_reset_window_time(reset_window_start, field_name="reset_window_start")[0]
            if reset_window_start is not None
            else None
        )
        self.reset_window_end = (
            normalize_reset_window_time(reset_window_end, field_name="reset_window_end")[0]
            if reset_window_end is not None
            else None
        )
        self.favorite_page_ready_policy = favorite_page_ready_policy
        self.after_cancel_click_ms = after_cancel_click_ms
        self.max_price_ocr_source = max_price_ocr_source
        self.max_iterations_user_value = max_iterations_user_value
        self.max_monitor_seconds_user_value = max_monitor_seconds_user_value
        self.records: list[BuyMaxPriceReadRecord] = []
        self.summary: BuyPriceReadSummary | None = None
        self.read_sequence = 0
        self.failed_ocr_attempts = 0
        self.actual_log_path: Path | None = None
        self._handle: TextIO | None = None
        self._defer_flushes = False
        self._pending_flush = False
        if log_path is not None:
            self.actual_log_path = resolve_price_read_log_path(log_path, run_id=run_id)
            self.actual_log_path.parent.mkdir(parents=True, exist_ok=True)
            self._handle = self.actual_log_path.open("w", encoding="utf-8")

    def close(self) -> None:
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    def defer_flushes(self) -> None:
        self._defer_flushes = True

    def resume_flushes(self, *, flush: bool = True) -> None:
        self._defer_flushes = False
        if flush:
            self.flush()

    def flush(self) -> None:
        if self._handle is not None and self._pending_flush:
            self._handle.flush()
            self._pending_flush = False

    def record_baseline(self, value: LivePriceRead) -> BuyMaxPriceReadRecord:
        record = BuyMaxPriceReadRecord(
            record_type="BASELINE",
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            run_id=self.run_id,
            iteration=0,
            raw_price=value.raw_text,
            price_b_value=value.b_value,
            price_base_value=value.base_value,
            confidence=value.confidence,
            preprocess_mode=value.preprocess_mode,
            ocr_config=value.tesseract_config_id,
            source=_source_for(value),
            **_decision_fields(value),
            metadata={"price": value.to_dict()},
        )
        self.records.append(record)
        self._write_line(_baseline_line(record), console=True)
        return record

    def record_current(
        self,
        *,
        value: LivePriceRead,
        last_value: LivePriceRead,
        iteration: int,
        elapsed_monitor_ms: int,
        comparison_result: str,
        fresh_capture_timestamp: str,
        submission_attempted: bool,
        confirmation_click_count: int,
    ) -> BuyMaxPriceReadRecord:
        self.read_sequence += 1
        record = BuyMaxPriceReadRecord(
            record_type="CURRENT_MAX_PRICE",
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            run_id=self.run_id,
            iteration=iteration,
            read_sequence=self.read_sequence,
            elapsed_monitor_ms=elapsed_monitor_ms,
            raw_price=value.raw_text,
            price_b_value=value.b_value,
            price_base_value=value.base_value,
            last_raw_price=last_value.raw_text,
            last_base_value=last_value.base_value,
            comparison_result=comparison_result,
            confidence=value.confidence,
            preprocess_mode=value.preprocess_mode,
            ocr_config=value.tesseract_config_id,
            source=_source_for(value),
            fresh_capture_timestamp=fresh_capture_timestamp,
            submission_attempted=submission_attempted,
            confirmation_click_count=confirmation_click_count,
            **_decision_fields(value),
            metadata={"current": value.to_dict(), "last": last_value.to_dict()},
        )
        self.records.append(record)
        self._write_line(_current_line(record), console=True)
        return record

    def record_failed_attempt(
        self,
        *,
        iteration: int,
        polling_attempt: int,
        raw_text: str | None,
        failure_reason: str,
        preprocess_mode: str,
        ocr_config: str | None,
        fresh_capture_timestamp: str,
        max_price_ocr_source: str | None = None,
        decision_text: str | None = None,
        decision_valid: bool | None = None,
        decision_failure_reason: str | None = None,
    ) -> BuyMaxPriceReadRecord:
        self.failed_ocr_attempts += 1
        record = BuyMaxPriceReadRecord(
            record_type="OCR_ATTEMPT_FAILED",
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            run_id=self.run_id,
            iteration=iteration,
            raw_price=raw_text,
            preprocess_mode=preprocess_mode,
            ocr_config=ocr_config,
            source="fast" if polling_attempt == 1 else "robust_fallback",
            fresh_capture_timestamp=fresh_capture_timestamp,
            polling_attempt=polling_attempt,
            failure_reason=failure_reason,
            max_price_ocr_source=max_price_ocr_source,
            decision_text=decision_text,
            decision_valid=decision_valid,
            decision_failure_reason=decision_failure_reason,
        )
        self.records.append(record)
        if self.include_failed_price_reads:
            self._write_line(_failed_line(record), console=False)
        return record

    def record_reset_price_click_intent(
        self,
        *,
        value: LivePriceRead,
        selection_attempted: bool,
        selection_click_count: int,
        submission_attempted: bool,
        confirmation_click_count: int,
    ) -> BuyMaxPriceReadRecord:
        record = BuyMaxPriceReadRecord(
            record_type="RESET_PRICE_CLICK_INTENT",
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            run_id=self.run_id,
            iteration=0,
            raw_price=value.raw_text,
            price_b_value=value.b_value,
            price_base_value=value.base_value,
            confidence=value.confidence,
            preprocess_mode=value.preprocess_mode,
            ocr_config=value.tesseract_config_id,
            source=_source_for(value),
            submission_attempted=submission_attempted,
            confirmation_click_count=confirmation_click_count,
            selection_attempted=selection_attempted,
            selection_click_count=selection_click_count,
            metadata={"selected_price": value.to_dict()},
        )
        self.records.append(record)
        self._write_line(_reset_price_click_intent_line(record), console=False)
        return record

    def record_reset_price_clicked(
        self,
        *,
        value: LivePriceRead,
        selection_attempted: bool,
        selection_click_count: int,
        submission_attempted: bool,
        confirmation_click_count: int,
    ) -> BuyMaxPriceReadRecord:
        record = BuyMaxPriceReadRecord(
            record_type="RESET_PRICE_CLICKED",
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            run_id=self.run_id,
            iteration=0,
            raw_price=value.raw_text,
            price_b_value=value.b_value,
            price_base_value=value.base_value,
            confidence=value.confidence,
            preprocess_mode=value.preprocess_mode,
            ocr_config=value.tesseract_config_id,
            source=_source_for(value),
            submission_attempted=submission_attempted,
            confirmation_click_count=confirmation_click_count,
            selection_attempted=selection_attempted,
            selection_click_count=selection_click_count,
            metadata={"selected_price": value.to_dict()},
        )
        self.records.append(record)
        self._write_line(_reset_price_clicked_line(record), console=True)
        return record

    def record_price_input_read(
        self,
        *,
        value: LivePriceRead,
        expected: LivePriceRead,
        result: str,
        polling_attempt: int,
        elapsed_ms: int,
        fresh_capture_timestamp: str,
        selection_attempted: bool,
        selection_click_count: int,
        submission_attempted: bool,
        confirmation_click_count: int,
    ) -> BuyMaxPriceReadRecord:
        matches = value.base_value == expected.base_value
        record = BuyMaxPriceReadRecord(
            record_type="PRICE_INPUT_READ",
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            run_id=self.run_id,
            iteration=0,
            raw_price=expected.raw_text,
            price_b_value=expected.b_value,
            price_base_value=expected.base_value,
            comparison_result=result,
            confidence=value.confidence,
            preprocess_mode=value.preprocess_mode,
            ocr_config=value.tesseract_config_id,
            source=_source_for(value),
            fresh_capture_timestamp=fresh_capture_timestamp,
            submission_attempted=submission_attempted,
            confirmation_click_count=confirmation_click_count,
            polling_attempt=polling_attempt,
            expected_base_value=expected.base_value,
            price_input_raw=value.raw_text,
            price_input_base_value=value.base_value,
            price_input_matches=matches,
            selection_attempted=selection_attempted,
            selection_click_count=selection_click_count,
            metadata={"price_input": value.to_dict(), "expected": expected.to_dict(), "elapsed_ms": elapsed_ms},
        )
        self.records.append(record)
        self._write_line(_price_input_line(record), console=True)
        return record

    def record_timing(
        self,
        *,
        record_type: str,
        iteration: int,
        metadata: dict[str, Any],
        console: bool = False,
    ) -> BuyMaxPriceReadRecord:
        record = BuyMaxPriceReadRecord(
            record_type=record_type,
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            run_id=self.run_id,
            iteration=iteration,
            metadata=metadata,
        )
        self.records.append(record)
        self._write_line(_timing_line(record), console=console)
        return record

    def write_summary(
        self,
        *,
        workflow_stopped_at: datetime,
        monitoring_started_at: datetime | None,
        baseline: LivePriceRead | None,
        current: LivePriceRead | None,
        reset_detected: bool,
        reset_detected_at: datetime | None,
        reset_iteration: int | None,
        final_result: str,
        submission_attempted: bool,
        confirmation_click_count: int,
        reset_price_selection_attempted: bool = False,
        reset_price_selection_click_count: int = 0,
        price_input: LivePriceRead | None = None,
        price_input_matches: bool | None = None,
        reset_window_active: bool = False,
        reset_window_expired: bool = False,
        stop_reason: str | None = None,
        total_iterations: int | None = None,
        reset_ratio: float | None = None,
        reset_ratio_min: float | None = None,
        reset_ratio_max: float | None = None,
        reset_candidate_valid: bool | None = None,
        reset_candidate_reject_reason: str | None = None,
        selected_price: LivePriceRead | None = None,
        max_price_click_count: int = 0,
        order_row: Any | None = None,
        success_quantity_less_than: int | None = None,
        final_verification_result: str | None = None,
        timeout_recovery_policy: str | None = None,
        timeout_recovery_count: int = 0,
        timeout_recovery_max_attempts: int | None = None,
        timeout_recovery_anchor_row: str | None = None,
        timeout_recovery_target_row: str | None = None,
        timeout_recovery_anchor_row_delay_ms: int | None = None,
        timeout_recovery_target_row_delay_ms: int | None = None,
        cancel_suppressed_count: int = 0,
        blind_cancel_prevented: bool = False,
        last_timeout_recovery_reason: str | None = None,
        adaptive_pacing_enabled: bool = False,
        adaptive_pacing_fast_iterations: int | None = None,
        adaptive_pacing_slow_iterations: int | None = None,
        adaptive_pacing_slowdown_percent: int | None = None,
        adaptive_pacing_multiplier: float | None = None,
        adaptive_pacing_current_mode: str | None = None,
        adaptive_pacing_slow_iteration_count: int = 0,
        adaptive_pacing_fast_iteration_count: int = 0,
        rejected_reset_recovery_count: int = 0,
        last_reset_candidate_reject_reason: str | None = None,
        row_reload_on_reset_candidate_rejected: bool = False,
        reset_candidate_validated_at: datetime | None = None,
        max_price_click_intent_at: datetime | None = None,
        max_price_clicked_at: datetime | None = None,
        submission_precheck_passed_at: datetime | None = None,
        submission_intent_recorded_at: datetime | None = None,
        buy_confirm_clicked_at: datetime | None = None,
        order_row_read_started_at: datetime | None = None,
        order_row_parsed_at: datetime | None = None,
        final_verification_at: datetime | None = None,
        ms_reset_detected_to_max_price_click: int | None = None,
        ms_reset_detected_to_buy_confirm_click: int | None = None,
        ms_reset_detected_to_order_row_read_started: int | None = None,
        ms_reset_detected_to_order_row_parsed: int | None = None,
        ms_reset_detected_to_final_verification: int | None = None,
        ms_max_price_click_to_buy_confirm_click: int | None = None,
        ms_buy_confirm_click_to_order_row_parsed: int | None = None,
        submit_fast_timing: dict[str, Any] | None = None,
    ) -> BuyPriceReadSummary:
        fast = submit_fast_timing or {}
        self.summary = BuyPriceReadSummary(
            run_id=self.run_id,
            mode=self.mode,
            favorite_row=self.favorite_row,
            workflow_started_at=self.workflow_started_at,
            workflow_stopped_at=workflow_stopped_at,
            monitoring_started_at=monitoring_started_at,
            baseline_raw=baseline.raw_text if baseline else None,
            baseline_base_value=baseline.base_value if baseline else None,
            total_current_price_reads=self.read_sequence,
            total_failed_ocr_attempts=self.failed_ocr_attempts,
            last_current_raw=current.raw_text if current else None,
            last_current_base_value=current.base_value if current else None,
            reset_detected=reset_detected,
            reset_detected_at=reset_detected_at,
            reset_iteration=reset_iteration,
            final_result=final_result,
            submission_attempted=submission_attempted,
            confirmation_click_count=confirmation_click_count,
            reset_price_selection_attempted=reset_price_selection_attempted,
            reset_price_selection_click_count=reset_price_selection_click_count,
            price_input_raw=price_input.raw_text if price_input else None,
            price_input_base_value=price_input.base_value if price_input else None,
            price_input_matches=price_input_matches,
            reset_window_start=self.reset_window_start,
            reset_window_end=self.reset_window_end,
            reset_window_active=reset_window_active,
            reset_window_expired=reset_window_expired,
            stop_reason=stop_reason,
            favorite_page_ready_policy=self.favorite_page_ready_policy,
            after_cancel_click_ms=self.after_cancel_click_ms,
            max_price_ocr_source=self.max_price_ocr_source,
            max_iterations_user_value=self.max_iterations_user_value,
            iteration_cap_enabled=(
                self.max_iterations_user_value > 0 if self.max_iterations_user_value is not None else None
            ),
            max_monitor_seconds_user_value=self.max_monitor_seconds_user_value,
            monitor_seconds_cap_enabled=(
                self.max_monitor_seconds_user_value > 0
                if self.max_monitor_seconds_user_value is not None
                else None
            ),
            total_iterations=total_iterations,
            total_price_reads=self.read_sequence,
            reset_ratio=reset_ratio,
            reset_ratio_min=reset_ratio_min,
            reset_ratio_max=reset_ratio_max,
            reset_candidate_valid=reset_candidate_valid,
            reset_candidate_reject_reason=reset_candidate_reject_reason,
            selected_price_raw=selected_price.raw_text if selected_price else None,
            selected_price_base_value=selected_price.base_value if selected_price else None,
            max_price_click_count=max_price_click_count,
            buy_confirm_clicked=confirmation_click_count > 0,
            post_submit_verification_attempted=order_row is not None or final_verification_result is not None,
            order_row_text=order_row.raw_text if order_row is not None else None,
            order_row_price_base_value=order_row.price_base_value if order_row is not None else None,
            order_row_quantity=order_row.quantity if order_row is not None else None,
            success_quantity_less_than=success_quantity_less_than,
            final_verification_result=final_verification_result,
            timeout_recovery_policy=timeout_recovery_policy,
            timeout_recovery_count=timeout_recovery_count,
            timeout_recovery_max_attempts=timeout_recovery_max_attempts,
            timeout_recovery_anchor_row=timeout_recovery_anchor_row,
            timeout_recovery_target_row=timeout_recovery_target_row,
            timeout_recovery_anchor_row_delay_ms=timeout_recovery_anchor_row_delay_ms,
            timeout_recovery_target_row_delay_ms=timeout_recovery_target_row_delay_ms,
            cancel_suppressed_count=cancel_suppressed_count,
            blind_cancel_prevented=blind_cancel_prevented,
            last_timeout_recovery_reason=last_timeout_recovery_reason,
            adaptive_pacing_enabled=adaptive_pacing_enabled,
            adaptive_pacing_fast_iterations=adaptive_pacing_fast_iterations,
            adaptive_pacing_slow_iterations=adaptive_pacing_slow_iterations,
            adaptive_pacing_slowdown_percent=adaptive_pacing_slowdown_percent,
            adaptive_pacing_multiplier=adaptive_pacing_multiplier,
            adaptive_pacing_current_mode=adaptive_pacing_current_mode,
            adaptive_pacing_slow_iteration_count=adaptive_pacing_slow_iteration_count,
            adaptive_pacing_fast_iteration_count=adaptive_pacing_fast_iteration_count,
            rejected_reset_recovery_count=rejected_reset_recovery_count,
            last_reset_candidate_reject_reason=last_reset_candidate_reject_reason,
            row_reload_on_reset_candidate_rejected=row_reload_on_reset_candidate_rejected,
            reset_candidate_validated_at=reset_candidate_validated_at,
            max_price_click_intent_at=max_price_click_intent_at,
            max_price_clicked_at=max_price_clicked_at,
            submission_precheck_passed_at=submission_precheck_passed_at,
            submission_intent_recorded_at=submission_intent_recorded_at,
            buy_confirm_clicked_at=buy_confirm_clicked_at,
            order_row_read_started_at=order_row_read_started_at,
            order_row_parsed_at=order_row_parsed_at,
            final_verification_at=final_verification_at,
            ms_reset_detected_to_max_price_click=ms_reset_detected_to_max_price_click,
            ms_reset_detected_to_buy_confirm_click=ms_reset_detected_to_buy_confirm_click,
            ms_reset_detected_to_order_row_read_started=ms_reset_detected_to_order_row_read_started,
            ms_reset_detected_to_order_row_parsed=ms_reset_detected_to_order_row_parsed,
            ms_reset_detected_to_final_verification=ms_reset_detected_to_final_verification,
            ms_max_price_click_to_buy_confirm_click=ms_max_price_click_to_buy_confirm_click,
            ms_buy_confirm_click_to_order_row_parsed=ms_buy_confirm_click_to_order_row_parsed,
            submit_fast_path_enabled=bool(fast.get("SubmitFastPathEnabled", False)),
            submit_fast_after_max_price_click_ms=fast.get("SubmitFastAfterMaxPriceClickMs"),
            submit_fast_force_fast_timing=fast.get("SubmitFastForceFastTiming"),
            submit_fast_deferred_flush_enabled=fast.get("SubmitFastDeferredFlushEnabled"),
            submit_fast_skip_confirm_button_ready=bool(fast.get("SubmitFastSkipConfirmButtonReady", False)),
            submit_fast_confirm_button_ready_skipped=bool(fast.get("SubmitFastConfirmButtonReadySkipped", False)),
            submit_fast_confirm_button_ready_skipped_at=_parse_dt(fast.get("SubmitFastConfirmButtonReadySkippedAt")),
            submit_fast_readiness_skip_under_50ms_acknowledged=fast.get(
                "SubmitFastReadinessSkipUnder50msAcknowledged"
            ),
            submit_fast_static_precheck_ready_at=_parse_dt(fast.get("SubmitFastStaticPrecheckReadyAt")),
            submit_fast_path_started_at=_parse_dt(fast.get("SubmitFastPathStartedAt")),
            submit_fast_max_price_click_requested_at=_parse_dt(fast.get("SubmitFastMaxPriceClickRequestedAt")),
            submit_fast_max_price_click_executed_at=_parse_dt(fast.get("SubmitFastMaxPriceClickExecutedAt")),
            submit_fast_after_max_price_wait_started_at=_parse_dt(fast.get("SubmitFastAfterMaxPriceWaitStartedAt")),
            submit_fast_after_max_price_wait_completed_at=_parse_dt(fast.get("SubmitFastAfterMaxPriceWaitCompletedAt")),
            submit_fast_dynamic_precheck_started_at=_parse_dt(fast.get("SubmitFastDynamicPrecheckStartedAt")),
            submit_fast_confirm_button_ready_started_at=_parse_dt(fast.get("SubmitFastConfirmButtonReadyStartedAt")),
            submit_fast_confirm_button_ready_passed_at=_parse_dt(fast.get("SubmitFastConfirmButtonReadyPassedAt")),
            submit_fast_confirm_resolve_started_at=_parse_dt(fast.get("SubmitFastConfirmResolveStartedAt")),
            submit_fast_confirm_resolve_completed_at=_parse_dt(fast.get("SubmitFastConfirmResolveCompletedAt")),
            submit_fast_submission_intent_started_at=_parse_dt(fast.get("SubmitFastSubmissionIntentStartedAt")),
            submit_fast_submission_intent_recorded_at=_parse_dt(fast.get("SubmitFastSubmissionIntentRecordedAt")),
            submit_fast_pre_confirm_flush_started_at=_parse_dt(fast.get("SubmitFastPreConfirmFlushStartedAt")),
            submit_fast_pre_confirm_flush_completed_at=_parse_dt(fast.get("SubmitFastPreConfirmFlushCompletedAt")),
            submit_fast_confirm_click_requested_at=_parse_dt(fast.get("SubmitFastConfirmClickRequestedAt")),
            submit_fast_confirm_clicked_at=_parse_dt(fast.get("SubmitFastConfirmClickedAt")),
            submit_fast_deferred_flush_started_at=_parse_dt(fast.get("SubmitFastDeferredFlushStartedAt")),
            submit_fast_deferred_flush_completed_at=_parse_dt(fast.get("SubmitFastDeferredFlushCompletedAt")),
            ms_reset_detected_to_submit_fast_path_started=fast.get("MsResetDetectedToSubmitFastPathStarted"),
            ms_reset_detected_to_submit_fast_max_price_click_executed=fast.get("MsResetDetectedToSubmitFastMaxPriceClickExecuted"),
            ms_submit_fast_max_price_click_to_wait_completed=fast.get("MsSubmitFastMaxPriceClickToWaitCompleted"),
            ms_submit_fast_wait_completed_to_dynamic_precheck_started=fast.get("MsSubmitFastWaitCompletedToDynamicPrecheckStarted"),
            ms_submit_fast_dynamic_precheck_duration=fast.get("MsSubmitFastDynamicPrecheckDuration"),
            ms_submit_fast_confirm_button_ready_duration=fast.get("MsSubmitFastConfirmButtonReadyDuration"),
            ms_submit_fast_confirm_resolve_duration=fast.get("MsSubmitFastConfirmResolveDuration"),
            ms_submit_fast_submission_intent_duration=fast.get("MsSubmitFastSubmissionIntentDuration"),
            ms_submit_fast_pre_confirm_flush_duration=fast.get("MsSubmitFastPreConfirmFlushDuration"),
            ms_submit_fast_confirm_click_duration=fast.get("MsSubmitFastConfirmClickDuration"),
            ms_submit_fast_max_price_click_to_confirm_clicked=fast.get("MsSubmitFastMaxPriceClickToConfirmClicked"),
            ms_submit_fast_reset_detected_to_confirm_clicked=fast.get("MsSubmitFastResetDetectedToConfirmClicked"),
        )
        self._write_line(_summary_line(self.summary), console=False)
        return self.summary

    def _write_line(self, line: str, *, console: bool) -> None:
        if self._handle is not None:
            self._handle.write(line + "\n")
            if self._defer_flushes:
                self._pending_flush = True
            else:
                self._handle.flush()
        if console and self.console_output is not None:
            self.console_output(_console_line(line))


def resolve_price_read_log_path(path: Path, *, run_id: str) -> Path:
    candidate = Path(path)
    parts = {part.lower() for part in candidate.parts}
    blocked = parts.intersection(_PROTECTED_PATH_PARTS)
    if blocked:
        raise LiveBuyWorkflowError(
            f"price-read log path must not target protected directories: {', '.join(sorted(blocked))}."
        )
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    root = Path.cwd().resolve()
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise LiveBuyWorkflowError("price-read log path must be project-local.") from exc
    if resolved.exists():
        resolved = resolved.with_name(f"{resolved.stem}.{run_id}{resolved.suffix}")
    return resolved


def _source_for(value: LivePriceRead) -> str:
    if value.metadata.get("max_price_ocr_source") == "digit-template":
        return "digit-template"
    return "robust_fallback" if value.metadata.get("robust_fallback") else "fast"


def _decision_fields(value: LivePriceRead) -> dict[str, Any]:
    return {
        "max_price_ocr_source": value.metadata.get("max_price_ocr_source", "engine"),
        "decision_text": value.metadata.get("decision_text", value.raw_text),
        "decision_base_value": value.metadata.get("decision_base_value", value.base_value),
        "decision_valid": value.metadata.get("decision_valid", True),
        "decision_failure_reason": value.metadata.get("decision_failure_reason"),
        "digit_template_text": value.metadata.get("digit_template_text"),
        "digit_template_base_value": value.metadata.get("digit_template_base_value"),
        "digit_template_valid": value.metadata.get("digit_template_valid"),
        "digit_template_confidence": value.metadata.get("digit_template_confidence"),
        "source_ocr_text": value.metadata.get("source_ocr_text"),
        "source_ocr_base_value": value.metadata.get("source_ocr_base_value"),
        "source_digit_agreement": value.metadata.get("source_digit_agreement"),
    }


def _baseline_line(record: BuyMaxPriceReadRecord) -> str:
    return (
        f"[{record.timestamp.isoformat(sep=' ', timespec='milliseconds')}] "
        f"BASELINE | LastMaxPrice={record.raw_price} | base={record.price_base_value} | "
        f"confidence={_fmt(record.confidence)} | source={record.source}"
    )


def _current_line(record: BuyMaxPriceReadRecord) -> str:
    return (
        f"[{record.timestamp.isoformat(sep=' ', timespec='milliseconds')}] "
        f"READ #{record.read_sequence} | iteration={record.iteration} | "
        f"CurrentMaxPrice={record.raw_price} | base={record.price_base_value} | "
        f"LastMaxPrice={record.last_raw_price} | result={record.comparison_result} | "
        f"confidence={_fmt(record.confidence)} | source={record.source}"
    )


def _failed_line(record: BuyMaxPriceReadRecord) -> str:
    return (
        f"[{record.timestamp.isoformat(sep=' ', timespec='milliseconds')}] "
        f"OCR_ATTEMPT_FAILED | iteration={record.iteration} | attempt={record.polling_attempt} | "
        f"raw={record.raw_price!r} | reason={record.failure_reason}"
    )


def _reset_price_click_intent_line(record: BuyMaxPriceReadRecord) -> str:
    return (
        f"[{record.timestamp.isoformat(sep=' ', timespec='milliseconds')}] "
        f"RESET_PRICE_CLICK_INTENT | SelectedPrice={record.raw_price} | "
        f"base={record.price_base_value} | click_count={record.selection_click_count}"
    )


def _reset_price_clicked_line(record: BuyMaxPriceReadRecord) -> str:
    return (
        f"[{record.timestamp.isoformat(sep=' ', timespec='milliseconds')}] "
        f"RESET_PRICE_CLICKED | SelectedPrice={record.raw_price} | "
        f"base={record.price_base_value} | click_count={record.selection_click_count}"
    )


def _price_input_line(record: BuyMaxPriceReadRecord) -> str:
    return (
        f"[{record.timestamp.isoformat(sep=' ', timespec='milliseconds')}] "
        f"PRICE_INPUT | Raw={record.price_input_raw} | Base={record.price_input_base_value} | "
        f"Expected={record.expected_base_value} | {record.comparison_result}"
    )


def _timing_line(record: BuyMaxPriceReadRecord) -> str:
    data = record.metadata
    prefix = f"[{record.timestamp.isoformat(sep=' ', timespec='milliseconds')}] {record.record_type}"
    if record.record_type == "RESET_TIMING_STARTED":
        return (
            f"{prefix} | iteration={record.iteration} | CurrentMaxPrice={data.get('current_raw')} | "
            f"LastMaxPrice={data.get('last_raw')} | reset_ratio={data.get('reset_ratio')}"
        )
    if record.record_type == "RESET_CANDIDATE_TIMING":
        return (
            f"{prefix} | ms_from_reset_detected={data.get('ms_from_reset_detected')} | "
            f"reset_candidate_valid={data.get('reset_candidate_valid')}"
        )
    if record.record_type == "RESET_PRICE_CLICK_TIMING":
        return (
            f"{prefix} | ms_from_reset_detected={data.get('ms_from_reset_detected')} | "
            f"click_count={data.get('click_count')}"
        )
    if record.record_type == "BUY_CONFIRM_TIMING":
        return (
            f"{prefix} | ms_from_reset_detected={data.get('ms_from_reset_detected')} | "
            f"ms_from_max_price_click={data.get('ms_from_max_price_click')} | "
            f"confirmation_click_count={data.get('confirmation_click_count')}"
        )
    if record.record_type == "ORDER_ROW_TIMING":
        return (
            f"{prefix} | ms_from_reset_detected={data.get('ms_from_reset_detected')} | "
            f"ms_from_confirm={data.get('ms_from_confirm')} | order_row_text={data.get('order_row_text')}"
        )
    if record.record_type == "FINAL_VERIFICATION_TIMING":
        return (
            f"{prefix} | result={data.get('result')} | "
            f"ms_from_reset_detected={data.get('ms_from_reset_detected')}"
        )
    return f"{prefix} | {data}"


def _summary_line(summary: BuyPriceReadSummary) -> str:
    return (
        "SUMMARY\n"
        f"RunId={summary.run_id}\n"
        f"Mode={summary.mode}\n"
        f"FavoriteRow={summary.favorite_row}\n"
        f"BaselinePrice={summary.baseline_raw}\n"
        f"TotalCurrentPriceReads={summary.total_current_price_reads}\n"
        f"FailedOcrAttempts={summary.total_failed_ocr_attempts}\n"
        f"LastCurrentMaxPrice={summary.last_current_raw}\n"
        f"ResetDetected={str(summary.reset_detected).lower()}\n"
        f"ResetDetectedAt={summary.reset_detected_at.isoformat() if summary.reset_detected_at else None}\n"
        f"ResetWindowStart={summary.reset_window_start}\n"
        f"ResetWindowEnd={summary.reset_window_end}\n"
        f"ResetWindowActive={str(summary.reset_window_active).lower()}\n"
        f"ResetWindowExpired={str(summary.reset_window_expired).lower()}\n"
        f"StopReason={summary.stop_reason}\n"
        f"FavoritePageReadyPolicy={summary.favorite_page_ready_policy}\n"
        f"AfterCancelClickMs={summary.after_cancel_click_ms}\n"
        f"MaxPriceOcrSource={summary.max_price_ocr_source}\n"
        f"MaxIterationsUserValue={summary.max_iterations_user_value}\n"
        f"IterationCapEnabled={summary.iteration_cap_enabled}\n"
        f"MaxMonitorSecondsUserValue={summary.max_monitor_seconds_user_value}\n"
        f"MonitorSecondsCapEnabled={summary.monitor_seconds_cap_enabled}\n"
        f"TotalIterations={summary.total_iterations}\n"
        f"TotalPriceReads={summary.total_price_reads}\n"
        f"ResetRatio={summary.reset_ratio}\n"
        f"ResetRatioMin={summary.reset_ratio_min}\n"
        f"ResetRatioMax={summary.reset_ratio_max}\n"
        f"ResetCandidateValid={summary.reset_candidate_valid}\n"
        f"ResetCandidateRejectReason={summary.reset_candidate_reject_reason}\n"
        f"SelectedPrice={summary.selected_price_raw}\n"
        f"SelectedPriceBaseValue={summary.selected_price_base_value}\n"
        f"MaxPriceClickCount={summary.max_price_click_count}\n"
        f"BuyConfirmClicked={str(summary.buy_confirm_clicked).lower()}\n"
        f"PostSubmitVerificationAttempted={str(summary.post_submit_verification_attempted).lower()}\n"
        f"OrderRowText={summary.order_row_text}\n"
        f"OrderRowPriceBaseValue={summary.order_row_price_base_value}\n"
        f"OrderRowQuantity={summary.order_row_quantity}\n"
        f"SuccessQuantityLessThan={summary.success_quantity_less_than}\n"
        f"FinalVerificationResult={summary.final_verification_result}\n"
        f"TimeoutRecoveryPolicy={summary.timeout_recovery_policy}\n"
        f"TimeoutRecoveryCount={summary.timeout_recovery_count}\n"
        f"TimeoutRecoveryMaxAttempts={summary.timeout_recovery_max_attempts}\n"
        f"TimeoutRecoveryAnchorRow={summary.timeout_recovery_anchor_row}\n"
        f"TimeoutRecoveryTargetRow={summary.timeout_recovery_target_row}\n"
        f"TimeoutRecoveryAnchorRowDelayMs={summary.timeout_recovery_anchor_row_delay_ms}\n"
        f"TimeoutRecoveryTargetRowDelayMs={summary.timeout_recovery_target_row_delay_ms}\n"
        f"CancelSuppressedCount={summary.cancel_suppressed_count}\n"
        f"BlindCancelPrevented={str(summary.blind_cancel_prevented).lower()}\n"
        f"LastTimeoutRecoveryReason={summary.last_timeout_recovery_reason}\n"
        f"AdaptivePacingEnabled={str(summary.adaptive_pacing_enabled).lower()}\n"
        f"AdaptivePacingFastIterations={summary.adaptive_pacing_fast_iterations}\n"
        f"AdaptivePacingSlowIterations={summary.adaptive_pacing_slow_iterations}\n"
        f"AdaptivePacingSlowdownPercent={summary.adaptive_pacing_slowdown_percent}\n"
        f"AdaptivePacingMultiplier={summary.adaptive_pacing_multiplier}\n"
        f"AdaptivePacingCurrentMode={summary.adaptive_pacing_current_mode}\n"
        f"AdaptivePacingSlowIterationCount={summary.adaptive_pacing_slow_iteration_count}\n"
        f"AdaptivePacingFastIterationCount={summary.adaptive_pacing_fast_iteration_count}\n"
        f"RejectedResetRecoveryCount={summary.rejected_reset_recovery_count}\n"
        f"LastResetCandidateRejectReason={summary.last_reset_candidate_reject_reason}\n"
        f"RowReloadOnResetCandidateRejected={str(summary.row_reload_on_reset_candidate_rejected).lower()}\n"
        f"ResetCandidateValidatedAt={summary.reset_candidate_validated_at.isoformat() if summary.reset_candidate_validated_at else None}\n"
        f"MaxPriceClickIntentAt={summary.max_price_click_intent_at.isoformat() if summary.max_price_click_intent_at else None}\n"
        f"MaxPriceClickedAt={summary.max_price_clicked_at.isoformat() if summary.max_price_clicked_at else None}\n"
        f"SubmissionPrecheckPassedAt={summary.submission_precheck_passed_at.isoformat() if summary.submission_precheck_passed_at else None}\n"
        f"SubmissionIntentRecordedAt={summary.submission_intent_recorded_at.isoformat() if summary.submission_intent_recorded_at else None}\n"
        f"BuyConfirmClickedAt={summary.buy_confirm_clicked_at.isoformat() if summary.buy_confirm_clicked_at else None}\n"
        f"OrderRowReadStartedAt={summary.order_row_read_started_at.isoformat() if summary.order_row_read_started_at else None}\n"
        f"OrderRowParsedAt={summary.order_row_parsed_at.isoformat() if summary.order_row_parsed_at else None}\n"
        f"FinalVerificationAt={summary.final_verification_at.isoformat() if summary.final_verification_at else None}\n"
        f"MsResetDetectedToMaxPriceClick={summary.ms_reset_detected_to_max_price_click}\n"
        f"MsResetDetectedToBuyConfirmClick={summary.ms_reset_detected_to_buy_confirm_click}\n"
        f"MsResetDetectedToOrderRowReadStarted={summary.ms_reset_detected_to_order_row_read_started}\n"
        f"MsResetDetectedToOrderRowParsed={summary.ms_reset_detected_to_order_row_parsed}\n"
        f"MsResetDetectedToFinalVerification={summary.ms_reset_detected_to_final_verification}\n"
        f"MsMaxPriceClickToBuyConfirmClick={summary.ms_max_price_click_to_buy_confirm_click}\n"
        f"MsBuyConfirmClickToOrderRowParsed={summary.ms_buy_confirm_click_to_order_row_parsed}\n"
        f"SubmitFastPathEnabled={str(summary.submit_fast_path_enabled).lower()}\n"
        f"SubmitFastAfterMaxPriceClickMs={summary.submit_fast_after_max_price_click_ms}\n"
        f"SubmitFastForceFastTiming={summary.submit_fast_force_fast_timing}\n"
        f"SubmitFastDeferredFlushEnabled={summary.submit_fast_deferred_flush_enabled}\n"
        f"SubmitFastSkipConfirmButtonReady={str(summary.submit_fast_skip_confirm_button_ready).lower()}\n"
        f"SubmitFastConfirmButtonReadySkipped={str(summary.submit_fast_confirm_button_ready_skipped).lower()}\n"
        f"SubmitFastConfirmButtonReadySkippedAt={summary.submit_fast_confirm_button_ready_skipped_at.isoformat() if summary.submit_fast_confirm_button_ready_skipped_at else None}\n"
        f"SubmitFastReadinessSkipUnder50msAcknowledged={summary.submit_fast_readiness_skip_under_50ms_acknowledged}\n"
        f"SubmitFastStaticPrecheckReadyAt={summary.submit_fast_static_precheck_ready_at.isoformat() if summary.submit_fast_static_precheck_ready_at else None}\n"
        f"SubmitFastPathStartedAt={summary.submit_fast_path_started_at.isoformat() if summary.submit_fast_path_started_at else None}\n"
        f"SubmitFastMaxPriceClickRequestedAt={summary.submit_fast_max_price_click_requested_at.isoformat() if summary.submit_fast_max_price_click_requested_at else None}\n"
        f"SubmitFastMaxPriceClickExecutedAt={summary.submit_fast_max_price_click_executed_at.isoformat() if summary.submit_fast_max_price_click_executed_at else None}\n"
        f"SubmitFastAfterMaxPriceWaitStartedAt={summary.submit_fast_after_max_price_wait_started_at.isoformat() if summary.submit_fast_after_max_price_wait_started_at else None}\n"
        f"SubmitFastAfterMaxPriceWaitCompletedAt={summary.submit_fast_after_max_price_wait_completed_at.isoformat() if summary.submit_fast_after_max_price_wait_completed_at else None}\n"
        f"SubmitFastDynamicPrecheckStartedAt={summary.submit_fast_dynamic_precheck_started_at.isoformat() if summary.submit_fast_dynamic_precheck_started_at else None}\n"
        f"SubmitFastConfirmButtonReadyStartedAt={summary.submit_fast_confirm_button_ready_started_at.isoformat() if summary.submit_fast_confirm_button_ready_started_at else None}\n"
        f"SubmitFastConfirmButtonReadyPassedAt={summary.submit_fast_confirm_button_ready_passed_at.isoformat() if summary.submit_fast_confirm_button_ready_passed_at else None}\n"
        f"SubmitFastConfirmResolveStartedAt={summary.submit_fast_confirm_resolve_started_at.isoformat() if summary.submit_fast_confirm_resolve_started_at else None}\n"
        f"SubmitFastConfirmResolveCompletedAt={summary.submit_fast_confirm_resolve_completed_at.isoformat() if summary.submit_fast_confirm_resolve_completed_at else None}\n"
        f"SubmitFastSubmissionIntentStartedAt={summary.submit_fast_submission_intent_started_at.isoformat() if summary.submit_fast_submission_intent_started_at else None}\n"
        f"SubmitFastSubmissionIntentRecordedAt={summary.submit_fast_submission_intent_recorded_at.isoformat() if summary.submit_fast_submission_intent_recorded_at else None}\n"
        f"SubmitFastPreConfirmFlushStartedAt={summary.submit_fast_pre_confirm_flush_started_at.isoformat() if summary.submit_fast_pre_confirm_flush_started_at else None}\n"
        f"SubmitFastPreConfirmFlushCompletedAt={summary.submit_fast_pre_confirm_flush_completed_at.isoformat() if summary.submit_fast_pre_confirm_flush_completed_at else None}\n"
        f"SubmitFastConfirmClickRequestedAt={summary.submit_fast_confirm_click_requested_at.isoformat() if summary.submit_fast_confirm_click_requested_at else None}\n"
        f"SubmitFastConfirmClickedAt={summary.submit_fast_confirm_clicked_at.isoformat() if summary.submit_fast_confirm_clicked_at else None}\n"
        f"SubmitFastDeferredFlushStartedAt={summary.submit_fast_deferred_flush_started_at.isoformat() if summary.submit_fast_deferred_flush_started_at else None}\n"
        f"SubmitFastDeferredFlushCompletedAt={summary.submit_fast_deferred_flush_completed_at.isoformat() if summary.submit_fast_deferred_flush_completed_at else None}\n"
        f"MsResetDetectedToSubmitFastPathStarted={summary.ms_reset_detected_to_submit_fast_path_started}\n"
        f"MsResetDetectedToSubmitFastMaxPriceClickExecuted={summary.ms_reset_detected_to_submit_fast_max_price_click_executed}\n"
        f"MsSubmitFastMaxPriceClickToWaitCompleted={summary.ms_submit_fast_max_price_click_to_wait_completed}\n"
        f"MsSubmitFastWaitCompletedToDynamicPrecheckStarted={summary.ms_submit_fast_wait_completed_to_dynamic_precheck_started}\n"
        f"MsSubmitFastDynamicPrecheckDuration={summary.ms_submit_fast_dynamic_precheck_duration}\n"
        f"MsSubmitFastConfirmButtonReadyDuration={summary.ms_submit_fast_confirm_button_ready_duration}\n"
        f"MsSubmitFastConfirmResolveDuration={summary.ms_submit_fast_confirm_resolve_duration}\n"
        f"MsSubmitFastSubmissionIntentDuration={summary.ms_submit_fast_submission_intent_duration}\n"
        f"MsSubmitFastPreConfirmFlushDuration={summary.ms_submit_fast_pre_confirm_flush_duration}\n"
        f"MsSubmitFastConfirmClickDuration={summary.ms_submit_fast_confirm_click_duration}\n"
        f"MsSubmitFastMaxPriceClickToConfirmClicked={summary.ms_submit_fast_max_price_click_to_confirm_clicked}\n"
        f"MsSubmitFastResetDetectedToConfirmClicked={summary.ms_submit_fast_reset_detected_to_confirm_clicked}\n"
        f"Result={summary.final_result}\n"
        f"ResetPriceSelectionAttempted={str(summary.reset_price_selection_attempted).lower()}\n"
        f"ResetPriceSelectionClickCount={summary.reset_price_selection_click_count}\n"
        f"PriceInput={summary.price_input_raw}\n"
        f"PriceInputMatches={summary.price_input_matches}\n"
        f"SubmissionAttempted={str(summary.submission_attempted).lower()}\n"
        f"ConfirmationClickCount={summary.confirmation_click_count}"
    )


def _console_line(line: str) -> str:
    if "BASELINE |" in line:
        timestamp = line.split("]", 1)[0].replace("[", "")
        time_part = _time_for_console(timestamp)
        price = line.split("LastMaxPrice=", 1)[1].split(" |", 1)[0]
        return f"[{time_part}] BASELINE - LastMaxPrice={price}"
    if "READ #" in line:
        timestamp = line.split("]", 1)[0].replace("[", "")
        time_part = _time_for_console(timestamp)
        prefix = line.split("READ #", 1)[1]
        number = prefix.split(" |", 1)[0]
        price = line.split("CurrentMaxPrice=", 1)[1].split(" |", 1)[0]
        result = line.split("result=", 1)[1].split(" |", 1)[0]
        return f"[{time_part}] READ #{number} - CurrentMaxPrice={price} - {result}"
    if "RESET_PRICE_CLICKED |" in line:
        timestamp = line.split("]", 1)[0].replace("[", "")
        time_part = _time_for_console(timestamp)
        price = line.split("SelectedPrice=", 1)[1].split(" |", 1)[0]
        return f"[{time_part}] RESET_PRICE_CLICKED - SelectedPrice={price}"
    if "PRICE_INPUT |" in line:
        timestamp = line.split("]", 1)[0].replace("[", "")
        time_part = _time_for_console(timestamp)
        raw = line.split("Raw=", 1)[1].split(" |", 1)[0]
        result = line.rsplit(" | ", 1)[-1]
        return f"[{time_part}] PRICE_INPUT - Raw={raw} - {result}"
    return line


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _parse_dt(value: object) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def _time_for_console(timestamp: str) -> str:
    try:
        return datetime.fromisoformat(timestamp).strftime("%H:%M:%S.%f")[:-3]
    except ValueError:
        return timestamp
