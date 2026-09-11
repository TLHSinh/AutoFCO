from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, time as datetime_time, timedelta
import time as time_module
from typing import Any, Protocol
from uuid import uuid4

from fc_auto.automation.action_executor import ActionExecutor
from fc_auto.domain.enums import LogLevel
from fc_auto.domain.errors import ActionExecutorError
from fc_auto.logging_system.structured_logger import StructuredLogger
from fc_auto.ocr.fixed_coordinate_ocr import FixedCoordinateOcrService
from fc_auto.safety.click_permission import ClickPermission
from fc_auto.safety.focus_guard import FocusGuard
from fc_auto.safety.region_guard import RegionGuard
from fc_auto.workflow.buy_state_verifier import ResolvedSemanticClick
from fc_auto.workflow.digit_template_shadow import DigitTemplateShadowRead, DigitTemplateShadowService
from fc_auto.workflow.live_buy_models import LiveBuyWorkflowError, LiveOrderRowRead, LivePriceRead
from fc_auto.workflow.live_sell_models import (
    CONFIRM_SELL_TOKEN,
    TRUSTED_MIN_PRICE_CLICK_TOKEN,
    LiveSellConfig,
    LiveSellEvent,
    LiveSellMode,
    LiveSellResult,
    LiveSellState,
    ResetMinPriceSelectionGuard,
    SellSubmissionGuard,
)
from fc_auto.workflow.sell_price_read_journal import SellPriceReadJournal
from fc_auto.workflow.sell_state_verifier import SellStateVerifier


SELL_MIN_PRICE_TARGET = "sell.min_price"
SELL_ORDER_ROW_TARGET = "sell.order_table_first_row"

_TERMINAL_STATES = frozenset(
    {
        LiveSellState.SUCCESS,
        LiveSellState.SUBMITTED_NOT_VERIFIED,
        LiveSellState.VERIFICATION_FAILED,
        LiveSellState.STOPPED,
        LiveSellState.ABORTED,
        LiveSellState.ABORTED_AFTER_SUBMIT,
        LiveSellState.ERROR,
        LiveSellState.ERROR_AFTER_SUBMIT,
    }
)

_ALLOWED_TRANSITIONS = {
    LiveSellState.WAITING_FOR_START: {
        LiveSellState.ARMING,
        LiveSellState.WAITING_FOR_GAME_FOREGROUND,
    },
    LiveSellState.ARMING: {LiveSellState.WAITING_FOR_START},
    LiveSellState.WAITING_FOR_GAME_FOREGROUND: {LiveSellState.GAME_FOREGROUND_ACQUIRED},
    LiveSellState.GAME_FOREGROUND_ACQUIRED: {LiveSellState.VERIFYING_WINDOW},
    LiveSellState.VERIFYING_WINDOW: {LiveSellState.SELECTING_PLAYER},
    LiveSellState.SELECTING_PLAYER: {LiveSellState.WAITING_FOR_PLAYER_SELECTION},
    LiveSellState.WAITING_FOR_PLAYER_SELECTION: {LiveSellState.OPENING_INITIAL_SELL_WINDOW},
    LiveSellState.OPENING_INITIAL_SELL_WINDOW: {LiveSellState.WAITING_FOR_SELL_WINDOW},
    LiveSellState.WAITING_FOR_SELL_WINDOW: {
        LiveSellState.READING_BASELINE_PRICE,
        LiveSellState.READING_CURRENT_PRICE,
        LiveSellState.TIMEOUT_OR_ROW_RELOAD_RECOVERY,
        LiveSellState.VERIFYING_ORDER_ROW,
    },
    LiveSellState.READING_BASELINE_PRICE: {LiveSellState.CLOSING_SELL_WINDOW},
    LiveSellState.CLOSING_SELL_WINDOW: {
        LiveSellState.WAITING_FOR_FAVORITE_PAGE,
        LiveSellState.MONITORING_RESET,
        LiveSellState.TIMEOUT_OR_ROW_RELOAD_RECOVERY,
    },
    LiveSellState.MONITORING_RESET: {
        LiveSellState.OPENING_SELL_WINDOW,
        LiveSellState.MONITOR_TIMEOUT,
    },
    LiveSellState.OPENING_SELL_WINDOW: {LiveSellState.WAITING_FOR_SELL_WINDOW},
    LiveSellState.READING_CURRENT_PRICE: {LiveSellState.COMPARING_PRICE},
    LiveSellState.COMPARING_PRICE: {
        LiveSellState.NO_RESET,
        LiveSellState.RESET_CANDIDATE_REJECTED,
        LiveSellState.RESET_DETECTED,
    },
    LiveSellState.NO_RESET: {LiveSellState.CLOSING_SELL_WINDOW},
    LiveSellState.RESET_CANDIDATE_REJECTED: {LiveSellState.CLOSING_SELL_WINDOW},
    LiveSellState.TIMEOUT_OR_ROW_RELOAD_RECOVERY: {
        LiveSellState.OPENING_SELL_WINDOW,
        LiveSellState.MONITORING_RESET,
    },
    LiveSellState.RESET_DETECTED: {LiveSellState.SELECTING_NEW_MIN_PRICE},
    LiveSellState.SELECTING_NEW_MIN_PRICE: {LiveSellState.SUBMITTING_SELL_ONCE},
    LiveSellState.SUBMITTING_SELL_ONCE: {LiveSellState.WAITING_FOR_FAVORITE_PAGE},
    LiveSellState.WAITING_FOR_FAVORITE_PAGE: {
        LiveSellState.MONITORING_RESET,
        LiveSellState.REOPENING_SELL_FOR_VERIFICATION,
        LiveSellState.TIMEOUT_OR_ROW_RELOAD_RECOVERY,
    },
    LiveSellState.REOPENING_SELL_FOR_VERIFICATION: {LiveSellState.WAITING_FOR_SELL_WINDOW},
    LiveSellState.VERIFYING_ORDER_ROW: set(),
    LiveSellState.MONITOR_TIMEOUT: set(),
}


class LiveSellOcrReader(Protocol):
    def read_order_row(
        self,
        *,
        preprocessing_mode: str,
        robust_fallback: bool,
        use_split_row_fallback: bool,
    ) -> LiveOrderRowRead | None: ...


class LiveSellDigitTemplateMinPriceReader(Protocol):
    def read_price(
        self,
        *,
        iteration: int,
        phase: str,
        fresh_capture_timestamp: str,
        preprocessing_mode: str,
        robust_fallback: bool,
    ) -> tuple[LivePriceRead | None, DigitTemplateShadowRead]: ...


class FixedCoordinateLiveSellOcrReader:
    """Reads only the direct SELL verification row from the calibrated profile."""

    def __init__(
        self,
        service: FixedCoordinateOcrService,
        *,
        title_contains: str = "FC ONLINE",
        tolerance_px: int = 5,
    ) -> None:
        self.service = service
        self.title_contains = title_contains
        self.tolerance_px = tolerance_px

    def read_order_row(
        self,
        *,
        preprocessing_mode: str,
        robust_fallback: bool,
        use_split_row_fallback: bool,
    ) -> LiveOrderRowRead | None:
        report = self.service.capture_targets(
            (SELL_ORDER_ROW_TARGET,),
            workflow="sell",
            title_contains=self.title_contains,
            verify_window=True,
            tolerance_px=self.tolerance_px,
            preprocessing_mode=preprocessing_mode,
            robust_ocr=True,
            compare_ocr_configs=robust_fallback,
            use_split_row_fallback=use_split_row_fallback,
            max_candidates_per_target=4 if robust_fallback else 1,
        )
        result = report.results[0]
        values = result.metadata.get("parsed_values", {})
        price = values.get("order_price_base_value")
        quantity = values.get("order_quantity_value")
        if not result.success or not isinstance(price, int) or not isinstance(quantity, int):
            return None
        return LiveOrderRowRead(
            raw_text=result.raw_text,
            price_base_value=price,
            quantity=quantity,
            parse_source=str(result.metadata.get("parse_source", "direct")),
            metadata=result.to_dict(),
        )


class FixedCoordinateDigitTemplateMinPriceReader:
    """Captures sell.min_price while reusing the selected profile's shared glyph set."""

    def __init__(
        self,
        service: FixedCoordinateOcrService,
        digit_template_service: DigitTemplateShadowService,
        *,
        title_contains: str = "FC ONLINE",
        tolerance_px: int = 5,
    ) -> None:
        self.service = service
        self.digit_template_service = digit_template_service
        self.title_contains = title_contains
        self.tolerance_px = tolerance_px

    def read_price(
        self,
        *,
        iteration: int,
        phase: str,
        fresh_capture_timestamp: str,
        preprocessing_mode: str,
        robust_fallback: bool,
    ) -> tuple[LivePriceRead | None, DigitTemplateShadowRead]:
        del preprocessing_mode, robust_fallback
        crop = self.service.capture_target_crop(
            SELL_MIN_PRICE_TARGET,
            workflow="sell",
            title_contains=self.title_contains,
            verify_window=True,
            tolerance_px=self.tolerance_px,
        )
        return self.digit_template_service.record_decision_read(
            crop,
            iteration=iteration,
            phase=phase,
            fresh_capture_timestamp=fresh_capture_timestamp,
        )


@dataclass(slots=True)
class LiveSellEventRecorder:
    structured_logger: StructuredLogger | None = None
    events: list[LiveSellEvent] = field(default_factory=list)

    def record(self, event: LiveSellEvent) -> None:
        self.events.append(event)
        if self.structured_logger is None:
            return
        if event.event_type in {"FOREGROUND_POLL", "OCR_READ_STARTED"}:
            level = LogLevel.DEBUG
        elif event.event_type in {"ERROR", "ABORTED", "CLICK_BLOCKED", "PROFILE_CAPABILITY_REJECTED"}:
            level = LogLevel.ERROR
        else:
            level = LogLevel.INFO
        self.structured_logger.log_event(
            level=level,
            message=event.message or event.event_type,
            event_type=event.event_type,
            state=event.state,
            metadata=event.to_dict(),
        )

    def flush(self) -> None:
        if self.structured_logger is None:
            return
        for handler in self.structured_logger.logger.handlers:
            handler.flush()


class GuardedSellSemanticClickService:
    """Executes SELL semantic clicks through the unchanged safety stack."""

    def __init__(
        self,
        *,
        verifier: SellStateVerifier,
        action_executor: ActionExecutor,
        recorder: LiveSellEventRecorder,
        run_id: str,
        mode: LiveSellMode,
        real_actions: bool,
        clock: Callable[[], datetime],
        monotonic: Callable[[], float],
        guard: SellSubmissionGuard,
    ) -> None:
        self.verifier = verifier
        self.action_executor = action_executor
        self.recorder = recorder
        self.run_id = run_id
        self.mode = mode
        self.real_actions = real_actions
        self.clock = clock
        self.monotonic = monotonic
        self.guard = guard

    def click(
        self,
        target_id: str,
        *,
        state: LiveSellState,
        iteration: int,
        last_price: int | None,
        current_price: int | None,
    ) -> ResolvedSemanticClick:
        resolved = self.verifier.resolve_click(target_id)
        self._record("CLICK_REQUESTED", target_id, resolved, state, iteration, last_price, current_price)
        policy = self.action_executor.safety_policy
        if policy is None:
            raise LiveBuyWorkflowError("ActionExecutor requires an explicit SafetyPolicy.")
        self.action_executor.click_permission = ClickPermission(
            safety_policy=policy,
            focus_guard=FocusGuard(
                expected_target=str(resolved.window.candidate.hwnd),
                provider=self.verifier.focus_provider(),
                require_focus=True,
            ),
            region_guard=RegionGuard({target_id: resolved.as_safe_region()}),
            require_running_workflow=True,
        )
        try:
            result = self.action_executor.click(
                resolved.screen_point["x"],
                resolved.screen_point["y"],
                button="left",
                metadata={
                    "semantic_target": target_id,
                    "local_point": resolved.local_point,
                    "screen_point": resolved.screen_point,
                    "armed_hwnd": resolved.window.candidate.hwnd,
                },
                region_id=target_id,
                workflow_state=state.value,
                action_type="click",
            )
        except ActionExecutorError as exc:
            self._record("CLICK_BLOCKED", target_id, resolved, state, iteration, last_price, current_price, str(exc))
            raise LiveBuyWorkflowError(str(exc)) from exc
        self._record(
            "CLICK_EXECUTED",
            target_id,
            resolved,
            state,
            iteration,
            last_price,
            current_price,
            "Executed one guarded left click." if not result.dry_run else "WOULD_CLICK; no input was sent.",
        )
        return resolved

    def _record(
        self,
        event_type: str,
        target_id: str,
        resolved: ResolvedSemanticClick,
        state: LiveSellState,
        iteration: int,
        last_price: int | None,
        current_price: int | None,
        message: str = "Semantic click passed profile, window, focus, region, and policy checks.",
    ) -> None:
        self.recorder.record(
            LiveSellEvent(
                run_id=self.run_id,
                timestamp=self.clock(),
                monotonic_timestamp=self.monotonic(),
                mode=self.mode.value,
                state=state.value,
                iteration=iteration,
                event_type=event_type,
                target_id=target_id,
                last_min_price=last_price,
                current_min_price=current_price,
                submission_attempted=self.guard.submission_attempted,
                confirmation_click_count=self.guard.confirmation_click_count,
                message=message,
                result="executed" if self.real_actions else "WOULD_CLICK",
                diagnostic_only=self.mode != LiveSellMode.EXECUTE,
                real_action=self.real_actions,
                metadata={
                    "local_point": resolved.local_point,
                    "local_region": resolved.local_region,
                    "screen_point": resolved.screen_point,
                    "screen_region": resolved.screen_region,
                    "armed_hwnd": resolved.window.candidate.hwnd,
                },
            )
        )


class LiveSellWorkflow:
    """Favorite-page SELL modal workflow patterned after the guarded BUY state machine."""

    def __init__(
        self,
        *,
        config: LiveSellConfig,
        verifier: SellStateVerifier,
        ocr_reader: LiveSellOcrReader,
        digit_template_decision_reader: LiveSellDigitTemplateMinPriceReader,
        action_executor: ActionExecutor,
        recorder: LiveSellEventRecorder | None = None,
        digit_template_service: DigitTemplateShadowService | None = None,
        clock: Callable[[], datetime] | None = None,
        monotonic: Callable[[], float] | None = None,
        sleeper: Callable[[float], None] | None = None,
        stop_requested: Callable[[], bool] | None = None,
        run_id: str | None = None,
        price_journal: SellPriceReadJournal | None = None,
    ) -> None:
        self.config = config
        self.verifier = verifier
        self.ocr_reader = ocr_reader
        self.digit_template_decision_reader = digit_template_decision_reader
        self.action_executor = action_executor
        self.recorder = recorder or LiveSellEventRecorder()
        self.digit_template_service = digit_template_service
        self.clock = clock or (lambda: datetime.now().astimezone())
        self.monotonic = monotonic or time_module.monotonic
        self.sleeper = sleeper or time_module.sleep
        self.stop_requested = stop_requested or (lambda: False)
        self.run_id = run_id or uuid4().hex
        self.workflow_started_at = price_journal.workflow_started_at if price_journal else self.clock()
        self.price_journal = price_journal
        self.state = LiveSellState.WAITING_FOR_START
        self.state_history = [self.state]
        self.iteration = 0
        self.last_min_price: LivePriceRead | None = None
        self.current_min_price: LivePriceRead | None = None
        self.order_row: LiveOrderRowRead | None = None
        self.sell_modal_proven_open = False
        self.reset_candidate_valid = False
        self.reset_candidate_reject_reason: str | None = None
        self.reset_ratio: float | None = None
        self.monitoring_started_at: datetime | None = None
        self.monitoring_started_monotonic: float | None = None
        self.reset_detected_at: datetime | None = None
        self.reset_detected_monotonic: float | None = None
        self.reset_iteration: int | None = None
        self.reset_window_expired = False
        self.timeout_recovery_count = 0
        self.cancel_suppressed_count = 0
        self.blind_cancel_prevented = False
        self.last_timeout_recovery_reason: str | None = None
        self.rejected_reset_recovery_count = 0
        self.adaptive_pacing_current_mode = "fast"
        self.adaptive_pacing_fast_iteration_count = 0
        self.adaptive_pacing_slow_iteration_count = 0
        self.post_submit_verification_attempted = False
        self.final_verification_result: str | None = None
        self.reset_candidate_validated_at: datetime | None = None
        self.min_price_click_intent_at: datetime | None = None
        self.min_price_clicked_at: datetime | None = None
        self.submission_precheck_passed_at: datetime | None = None
        self.submission_intent_recorded_at: datetime | None = None
        self.sell_confirm_clicked_at: datetime | None = None
        self.order_row_read_started_at: datetime | None = None
        self.order_row_parsed_at: datetime | None = None
        self.final_verification_at: datetime | None = None
        self.submit_fast_times: dict[str, datetime] = {}
        self.submit_fast_monotonic_times: dict[str, float] = {}
        self._submit_fast_defer_noncritical_flush_active = False
        self.guard = SellSubmissionGuard(
            armed_run_id=self.run_id,
            submission_allowed=self.config.submit_permission,
        )
        self.reset_selection_guard = ResetMinPriceSelectionGuard(armed_run_id=self.run_id)
        self.clicks = GuardedSellSemanticClickService(
            verifier=verifier,
            action_executor=action_executor,
            recorder=self.recorder,
            run_id=self.run_id,
            mode=self.config.mode,
            real_actions=self.config.enable_real_actions,
            clock=self.clock,
            monotonic=self.monotonic,
            guard=self.guard,
        )

    def run(self) -> LiveSellResult:
        try:
            return self._run()
        except KeyboardInterrupt:
            self.action_executor.safety_controller.emergency_stop(
                metadata={"run_id": self.run_id, "workflow": "sell", "source": "Ctrl+C"}
            )
            return self._finish(
                LiveSellState.ABORTED_AFTER_SUBMIT if self.guard.submission_attempted else LiveSellState.STOPPED,
                False,
                "emergency_stop",
                "Emergency stop requested; no further SELL clicks are allowed.",
            )
        except LiveBuyWorkflowError as exc:
            terminal = LiveSellState.ERROR_AFTER_SUBMIT if self.guard.submission_attempted else LiveSellState.ABORTED
            self._emit("ABORTED", str(exc), result=terminal.value)
            return self._finish(terminal, False, "safety_abort", str(exc))
        except Exception as exc:
            terminal = LiveSellState.ERROR_AFTER_SUBMIT if self.guard.submission_attempted else LiveSellState.ERROR
            self.action_executor.safety_controller.fail(exc, metadata={"run_id": self.run_id, "workflow": "sell"})
            self._emit("ERROR", str(exc), result=terminal.value)
            return self._finish(terminal, False, "error", str(exc))
        finally:
            self.recorder.flush()
            if self.price_journal is not None:
                self.price_journal.close()
            if self.digit_template_service is not None:
                self.digit_template_service.close()

    def _run(self) -> LiveSellResult:
        self._set_state(LiveSellState.ARMING)
        self._emit(
            "ARMED",
            "Favorite SELL run armed with independent SELL action and submission gates.",
            metadata={"config": self.config.to_dict()},
        )
        self._emit(
            "SELL_CAPABILITY_STATUS",
            "Favorite SELL capability remains separately gated from the fixed-profile BUY status.",
            result=self.config.workflow_capability_status,
            metadata={
                "capability": "favorite_sell",
                "status": self.config.workflow_capability_status,
                "diagnostic_allowed": self.config.allow_unvalidated_profile_diagnostic,
            },
        )
        if self.config.submit_fast_path.enabled and self.config.submit_fast_path.precompute_static_prechecks:
            self._mark_submit_fast_timing(
                "static_precheck_started",
                "SUBMIT_FAST_STATIC_PRECHECK_STARTED",
                "SELL submit-fast static prechecks started before monitoring.",
            )
            self._validate_submission_static_preconditions()
            self._mark_submit_fast_timing(
                "static_precheck_ready",
                "SUBMIT_FAST_STATIC_PRECHECK_READY",
                "SELL static submission prechecks passed; dynamic guards remain required before confirm.",
            )
        self._wait_for_start()
        self._wait_for_foreground()
        self._set_state(LiveSellState.VERIFYING_WINDOW)
        snapshot = self.verifier.verify_window()
        self._emit("WINDOW_VERIFIED", "Exactly one armed FC Online window matches the selected physical profile.", metadata={"window": snapshot.to_dict()})
        if not self.verifier.favorite_page_ready():
            raise LiveBuyWorkflowError("Manual Favorite-page start precondition is not confirmed for SELL.")
        self._validate_timeout_anchor()
        if self.config.reset_window_enabled and self._wait_until_reset_window():
            self.reset_window_expired = True
            return self._finish(LiveSellState.STOPPED, True, "reset_window_expired", "Reset window expired before the first SELL click.")

        self._set_state(LiveSellState.SELECTING_PLAYER)
        self._click(self.config.row_target_id)
        self._set_state(LiveSellState.WAITING_FOR_PLAYER_SELECTION)
        self._delay_ms(self._effective_delay_ms("after_row_select_ms"))

        self._set_state(LiveSellState.OPENING_INITIAL_SELL_WINDOW)
        baseline = self._open_and_read_sell_modal(iteration=0, phase="baseline", allow_recovery=False)
        if baseline is None:
            raise LiveBuyWorkflowError("Initial SELL modal min-price readiness timed out; cancel was suppressed before modal proof.")
        self._set_state(LiveSellState.READING_BASELINE_PRICE)
        self.last_min_price = baseline
        self._emit_price("BASELINE_MIN_PRICE_CAPTURED", baseline, "Baseline SELL min price captured.")
        self._record_baseline_price(baseline)
        self._set_state(LiveSellState.CLOSING_SELL_WINDOW)
        self._cancel_proven_modal("initial_cancel")
        if self.config.mode == LiveSellMode.CLICK_SMOKE_TEST:
            self._delay_ms(self._effective_delay_ms("after_cancel_click_ms"))
            return self._finish(LiveSellState.STOPPED, True, "click_smoke_test_complete", "SELL click smoke test completed without selection or submit.")
        self._after_cancel("initial_cancel")
        return self._monitor()

    def _monitor(self) -> LiveSellResult:
        self._set_state(LiveSellState.MONITORING_RESET)
        self.monitoring_started_at = self.clock()
        self.monitoring_started_monotonic = self.monotonic()
        self._emit("MONITORING_STARTED", "SELL min-price reset monitoring started; submit remains gated.")
        while True:
            self._check_stop()
            elapsed_ms = int((self.monotonic() - self.monitoring_started_monotonic) * 1000)
            limit = self._check_monitoring_limits(elapsed_ms)
            if limit is not None:
                return limit
            self.iteration += 1
            self._select_adaptive_pacing_for_iteration()
            self._set_state(LiveSellState.OPENING_SELL_WINDOW)
            current = self._open_and_read_sell_modal(
                iteration=self.iteration,
                phase="current",
                allow_recovery=True,
            )
            if current is None:
                return self._finish(
                    LiveSellState.ABORTED,
                    False,
                    "sell_window_open_timeout",
                    "SELL modal readiness timed out before proof; no cancel, min-price, or confirm click was sent.",
                )
            self._set_state(LiveSellState.READING_CURRENT_PRICE)
            self.current_min_price = current
            self._emit_price("CURRENT_MIN_PRICE_CAPTURED", current, "Current SELL min price captured.")
            self._set_state(LiveSellState.COMPARING_PRICE)
            if self.last_min_price is None:
                raise LiveBuyWorkflowError("SELL reset comparison requires a baseline min price.")
            if current.base_value == self.last_min_price.base_value:
                self._record_current_price(current, comparison_result="NO_RESET", elapsed_monitor_ms=elapsed_ms)
                self._set_state(LiveSellState.NO_RESET)
                self._emit_price("NO_RESET", current, "SELL min price is unchanged.")
                self._set_state(LiveSellState.CLOSING_SELL_WINDOW)
                self._cancel_proven_modal("no_reset")
                self._after_cancel("no_reset")
                self._delay_ms(self._effective_delay_ms("loop_delay_ms"))
                self._set_state(LiveSellState.MONITORING_RESET)
                continue

            validation = self._validate_reset_candidate(current)
            if not validation["valid"]:
                self._record_current_price(
                    current,
                    comparison_result="RESET_CANDIDATE_REJECTED",
                    elapsed_monitor_ms=elapsed_ms,
                    metadata=validation,
                )
                self._set_state(LiveSellState.RESET_CANDIDATE_REJECTED)
                self._emit("RESET_CANDIDATE_REJECTED", "Changed SELL min price failed ratio validation.", result="rejected", metadata=validation)
                self._set_state(LiveSellState.CLOSING_SELL_WINDOW)
                self._cancel_proven_modal("reset_candidate_rejected")
                self._after_cancel("reset_candidate_rejected")
                if self.config.row_reload_on_reset_candidate_rejected or self.config.timeout_recovery.row_reload_on_reset_candidate_rejected:
                    self.rejected_reset_recovery_count += 1
                    self._reload_favorite_rows("reset_candidate_rejected")
                self._delay_ms(self._effective_delay_ms("loop_delay_ms"))
                self._set_state(LiveSellState.MONITORING_RESET)
                continue

            self._set_state(LiveSellState.RESET_DETECTED)
            self.reset_candidate_valid = True
            self.reset_candidate_reject_reason = None
            self.reset_detected_at = self.clock()
            self.reset_detected_monotonic = self.monotonic()
            self.reset_iteration = self.iteration
            self._record_current_price(
                current,
                comparison_result="RESET_DETECTED",
                elapsed_monitor_ms=elapsed_ms,
                metadata=validation,
            )
            self._record_reset_timing_started(validation)
            self._emit_price("RESET_DETECTED", current, "A changed positive SELL min price was detected.", metadata=validation)
            self.reset_candidate_validated_at = self.clock()
            self._record_reset_candidate_timing()
            self._emit("RESET_CANDIDATE_VALIDATED", "SELL reset candidate passed explicit ratio validation.", result="validated", metadata=validation)
            if self.config.mode == LiveSellMode.MONITOR_TEST:
                return self._finish(
                    LiveSellState.STOPPED,
                    True,
                    "reset_detected_monitor_test",
                    "SELL reset detected; monitor-test stopped before min-price selection or confirm.",
                )
            if self.config.mode == LiveSellMode.EXECUTE and self.config.submit_fast_path.enabled:
                self._mark_submit_fast_timing(
                    "path_started",
                    "SUBMIT_FAST_PATH_STARTED",
                    "SELL submit-fast path started after validated reset detection.",
                )
                self._mark_submit_fast_timing(
                    "min_price_click_requested",
                    "SUBMIT_FAST_MIN_PRICE_CLICK_REQUESTED",
                    "SELL submit-fast path is requesting the one permitted min-price click.",
                    target_id="sell.min_price_click",
                )
                self._begin_submit_fast_noncritical_flush_deferral()
            self._select_min_price_once()
            if self.config.mode == LiveSellMode.EXECUTE and self.config.submit_fast_path.enabled:
                self._mark_submit_fast_timing(
                    "min_price_click_executed",
                    "SUBMIT_FAST_MIN_PRICE_CLICK_EXECUTED",
                    "SELL submit-fast path completed the one permitted min-price click.",
                    target_id="sell.min_price_click",
                )
            if self.config.mode == LiveSellMode.RESET_PRICE_TEST:
                return self._finish(
                    LiveSellState.STOPPED,
                    True,
                    "reset_price_selection_complete",
                    "SELL min price selected exactly once; reset-price-test stopped before confirm.",
                )
            return self._execute_after_selection()

    def _execute_after_selection(self) -> LiveSellResult:
        submit_fast = self.config.submit_fast_path.enabled
        if submit_fast:
            wait_ms = self._submit_fast_after_min_price_click_delay_ms()
            self._mark_submit_fast_timing(
                "after_min_price_wait_started",
                "SUBMIT_FAST_AFTER_MIN_PRICE_WAIT_STARTED",
                f"Waiting {wait_ms} ms after SELL min-price click.",
                metadata={"wait_ms": wait_ms},
            )
            self._delay_ms(wait_ms)
            self._mark_submit_fast_timing(
                "after_min_price_wait_completed",
                "SUBMIT_FAST_AFTER_MIN_PRICE_WAIT_COMPLETED",
                "SELL submit-fast wait completed.",
                metadata={"wait_ms": wait_ms},
            )
        else:
            self._delay_ms(self._effective_delay_ms("after_max_price_click_ms"))
        self._run_submission_precheck(submit_fast=submit_fast)
        self._submit_once(submit_fast=submit_fast)
        return self._verify_post_submit()

    def _validate_submission_static_preconditions(self) -> None:
        if self.config.mode != LiveSellMode.EXECUTE:
            raise LiveBuyWorkflowError("SELL confirmation is execute-only.")
        if self.config.workflow_capability_status != "validated":
            raise LiveBuyWorkflowError("PROFILE_NOT_VALIDATED_FOR_EXECUTE: Favorite SELL capability is not validated.")
        if not self.config.enable_real_actions or not self.config.allow_submit_sell:
            raise LiveBuyWorkflowError("SELL execute requires real actions and --allow-submit-sell.")
        if self.config.confirm_submit_token != CONFIRM_SELL_TOKEN:
            raise LiveBuyWorkflowError("SELL execute requires --confirm-submit-token CONFIRM_SINGLE_SELL.")
        if self.config.trusted_min_price_click_token != TRUSTED_MIN_PRICE_CLICK_TOKEN:
            raise LiveBuyWorkflowError("SELL execute requires --trusted-min-price-click-token TRUST_SELL_MIN_PRICE_CLICK.")
        if not self.config.submit_permission or not self.config.trusted_min_price_click_permission:
            raise LiveBuyWorkflowError("SELL submit gates are not satisfied.")
        if self.guard.submission_attempted or self.guard.confirmation_click_count != 0:
            raise LiveBuyWorkflowError("Initial SELL single-submit invariant is not clean.")
        findings = {(item.category, item.target_id): item for item in self.verifier.profile.validate_profile().findings}
        for target_id in ("sell.min_price_click", "sell.confirm_button"):
            finding = findings.get(("click_target", target_id))
            if finding is None or not finding.valid or finding.status != "ready":
                raise LiveBuyWorkflowError(f"Required SELL submit target {target_id!r} is not READY.")

    def _run_submission_precheck(self, *, submit_fast: bool = False) -> None:
        if submit_fast:
            self._mark_submit_fast_timing(
                "dynamic_precheck_started",
                "SUBMIT_FAST_DYNAMIC_PRECHECK_STARTED",
                "SELL dynamic pre-confirm checks started.",
                target_id="sell.confirm_button",
            )
        self._validate_submission_static_preconditions()
        if self.current_min_price is None or self.current_min_price.base_value <= 0:
            raise LiveBuyWorkflowError("SELL submission requires a valid positive CurrentMinPrice.")
        if not self.reset_candidate_valid:
            raise LiveBuyWorkflowError("SELL submission requires a validated reset candidate.")
        if not self.sell_modal_proven_open:
            raise LiveBuyWorkflowError("SELL confirmation requires a proven-open SELL modal.")
        if self.reset_selection_guard.selection_click_count != 1:
            raise LiveBuyWorkflowError("SELL confirmation requires exactly one min-price selection click.")
        if self.guard.submission_attempted or self.guard.confirmation_click_count != 0:
            raise LiveBuyWorkflowError("SELL confirmation has already been attempted.")
        self.verifier.verify_window()
        if self.config.submit_fast_path.skip_confirm_button_ready:
            self._mark_submit_fast_timing(
                "confirm_button_ready_skipped",
                "SUBMIT_FAST_CONFIRM_BUTTON_READY_SKIPPED",
                "SELL submit-fast-path skipped confirm_button_ready() by explicit opt-in; all other guards remain enabled.",
                target_id="sell.confirm_button",
                metadata={
                    "skipped_check": "verifier.confirm_button_ready",
                    "checks_still_enabled": [
                        "verifier.verify_window",
                        "verifier.resolve_click",
                        "ClickPermission",
                        "FocusGuard",
                        "RegionGuard",
                        "SafetyPolicy",
                        "single_submit_guard",
                    ],
                },
            )
        else:
            if submit_fast:
                self._mark_submit_fast_timing(
                    "confirm_button_ready_started",
                    "SUBMIT_FAST_CONFIRM_BUTTON_READY_STARTED",
                    "SELL confirm-button readiness check started.",
                    target_id="sell.confirm_button",
                )
            if not self.verifier.confirm_button_ready():
                raise LiveBuyWorkflowError("SELL confirm button state could not be established in its fixed ROI.")
            if submit_fast:
                self._mark_submit_fast_timing(
                    "confirm_button_ready_passed",
                    "SUBMIT_FAST_CONFIRM_BUTTON_READY_PASSED",
                    "SELL confirm-button readiness check passed.",
                    target_id="sell.confirm_button",
                )
        if submit_fast:
            self._mark_submit_fast_timing(
                "confirm_resolve_started",
                "SUBMIT_FAST_CONFIRM_RESOLVE_STARTED",
                "SELL semantic confirm target resolution started.",
                target_id="sell.confirm_button",
            )
        self.verifier.resolve_click("sell.confirm_button")
        if submit_fast:
            self._mark_submit_fast_timing(
                "confirm_resolve_completed",
                "SUBMIT_FAST_CONFIRM_RESOLVE_COMPLETED",
                "SELL semantic confirm target resolution completed.",
                target_id="sell.confirm_button",
            )
        self.submission_precheck_passed_at = self.clock()
        self._emit("SUBMISSION_PRECHECK_PASSED", "SELL dynamic submission precheck passed immediately before confirm.", target_id="sell.confirm_button")
        if submit_fast:
            self._emit(
                "SUBMIT_FAST_DYNAMIC_PRECHECK_PASSED",
                "SELL submit-fast dynamic pre-confirm checks passed.",
                target_id="sell.confirm_button",
                metadata=self._submit_fast_timing_metadata(),
            )

    def _select_min_price_once(self) -> None:
        if self.current_min_price is None:
            raise LiveBuyWorkflowError("SELL min-price selection requires CurrentMinPrice.")
        if self.config.mode == LiveSellMode.EXECUTE and not self.config.trusted_min_price_click_permission:
            raise LiveBuyWorkflowError("Trusted SELL min-price-click gate is not satisfied.")
        self._set_state(LiveSellState.SELECTING_NEW_MIN_PRICE)
        self.reset_selection_guard.prepare_selection(self.current_min_price.base_value)
        self.min_price_click_intent_at = self.clock()
        self._emit("RESET_PRICE_CLICK_INTENT_RECORDED", "One SELL min-price click intent was recorded.", target_id="sell.min_price_click")
        self._record_min_price_selection("RESET_MIN_PRICE_CLICK_INTENT")
        self._flush_or_defer("SELL min-price click intent was recorded before the click.")
        self._click("sell.min_price_click")
        self.reset_selection_guard.record_selection_clicked(self.clock())
        self.min_price_clicked_at = self.reset_selection_guard.selection_clicked_at
        self._emit_price("RESET_PRICE_CLICKED", self.current_min_price, "Clicked sell.min_price_click exactly once.")
        self._record_min_price_selection("RESET_MIN_PRICE_CLICKED")
        self._record_timing(
            "RESET_MIN_PRICE_CLICK_TIMING",
            {
                "ms_from_reset_detected": _ms_between(self.reset_detected_at, self.min_price_clicked_at),
                "click_count": self.reset_selection_guard.selection_click_count,
            },
        )

    def _submit_once(self, *, submit_fast: bool = False) -> None:
        if self.current_min_price is None:
            raise LiveBuyWorkflowError("SELL submit requires CurrentMinPrice.")
        self._set_state(LiveSellState.SUBMITTING_SELL_ONCE)
        if submit_fast:
            self._mark_submit_fast_timing(
                "submission_intent_started",
                "SUBMIT_FAST_SUBMISSION_INTENT_STARTED",
                "SELL submission intent recording started.",
                target_id="sell.confirm_button",
            )
        self.guard.prepare_confirmation(self.current_min_price.base_value)
        self.submission_intent_recorded_at = self.clock()
        self._set_submit_fast_time("submission_intent_recorded", timestamp=self.submission_intent_recorded_at)
        self._emit(
            "SUBMISSION_INTENT_RECORDED",
            "Single SELL submission intent was recorded before the confirm click.",
            target_id="sell.confirm_button",
            metadata={"submission_guard": self.guard.to_dict()},
        )
        if submit_fast:
            self._emit(
                "SUBMIT_FAST_SUBMISSION_INTENT_RECORDED",
                "SELL submission intent was recorded before confirm.",
                target_id="sell.confirm_button",
                metadata=self._submit_fast_timing_metadata(),
            )
        if submit_fast and self.config.submit_fast_path.defer_noncritical_flush:
            self._emit(
                "SUBMIT_FAST_NONCRITICAL_FLUSH_DEFERRED",
                "SELL noncritical flushes remain deferred until after SELL_CONFIRM_CLICKED.",
                target_id="sell.confirm_button",
                result="deferred",
            )
        else:
            if submit_fast:
                self._mark_submit_fast_timing(
                    "pre_confirm_flush_started",
                    "SUBMIT_FAST_PRE_CONFIRM_FLUSH_STARTED",
                    "SELL pre-confirm recorder flush started.",
                    target_id="sell.confirm_button",
                )
            self.recorder.flush()
            if submit_fast:
                self._mark_submit_fast_timing(
                    "pre_confirm_flush_completed",
                    "SUBMIT_FAST_PRE_CONFIRM_FLUSH_COMPLETED",
                    "SELL pre-confirm recorder flush completed.",
                    target_id="sell.confirm_button",
                )
                self.recorder.flush()
        if submit_fast:
            self._mark_submit_fast_timing(
                "confirm_click_requested",
                "SUBMIT_FAST_CONFIRM_CLICK_REQUESTED",
                "SELL submit-fast path is requesting the one permitted confirm click.",
                target_id="sell.confirm_button",
            )
        self._click("sell.confirm_button")
        self.guard.record_confirmation_clicked(self.clock())
        self.sell_confirm_clicked_at = self.guard.confirmation_clicked_at
        self._set_submit_fast_time("confirm_clicked", timestamp=self.sell_confirm_clicked_at)
        self._emit(
            "SELL_CONFIRM_CLICKED",
            "SELL confirm clicked exactly once through the guarded semantic click path.",
            target_id="sell.confirm_button",
            parsed_price=self.current_min_price.base_value,
        )
        self._record_timing(
            "SELL_CONFIRM_TIMING",
            {
                "ms_from_reset_detected": _ms_between(self.reset_detected_at, self.sell_confirm_clicked_at),
                "ms_from_min_price_click": _ms_between(self.min_price_clicked_at, self.sell_confirm_clicked_at),
                "confirmation_click_count": self.guard.confirmation_click_count,
            },
        )
        if submit_fast:
            self._emit(
                "SUBMIT_FAST_CONFIRM_CLICKED",
                "SELL submit-fast confirmation click completed.",
                target_id="sell.confirm_button",
                result="clicked_once",
                metadata=self._submit_fast_timing_metadata(),
            )
            self._finish_submit_fast_noncritical_flush_deferral()
            self._emit(
                "SUBMIT_FAST_TIMING_SUMMARY",
                "SELL submit-fast timing summary recorded.",
                target_id="sell.confirm_button",
                metadata=self._submit_fast_timing_metadata(),
            )
        else:
            self.recorder.flush()
        self._delay_ms(self._effective_delay_ms("after_confirm_click_ms"))

    def _verify_post_submit(self) -> LiveSellResult:
        self.post_submit_verification_attempted = True
        self._set_state(LiveSellState.WAITING_FOR_FAVORITE_PAGE)
        if not self._wait_for_favorite_page(self.config.timing.favorite_page_timeout_ms):
            self._complete_final_verification("favorite_page_timeout_after_submit")
            return self._finish(LiveSellState.SUBMITTED_NOT_VERIFIED, False, "favorite_page_timeout_after_submit", "SELL may have been submitted once, but Favorite-page return was not verified.")
        self._set_state(LiveSellState.REOPENING_SELL_FOR_VERIFICATION)
        self._delay_ms(self._effective_delay_ms("post_submit_reopen_delay_ms"))
        ready = self._open_and_read_sell_modal(iteration=self.iteration, phase="post_submit", allow_recovery=False)
        if ready is None:
            self._complete_final_verification("post_submit_sell_window_unreadable")
            return self._finish(LiveSellState.SUBMITTED_NOT_VERIFIED, False, "post_submit_sell_window_unreadable", "SELL was submitted once, but post-submit SELL modal readiness was not verified.")
        self._set_state(LiveSellState.VERIFYING_ORDER_ROW)
        self.order_row_read_started_at = self.clock()
        self.order_row = self._read_order_row()
        if self.order_row is None:
            self._complete_final_verification("order_row_unreadable")
            return self._finish(LiveSellState.SUBMITTED_NOT_VERIFIED, False, "order_row_unreadable", "SELL was submitted once, but direct first-row OCR did not verify it.")
        self.order_row_parsed_at = self.clock()
        self._record_timing(
            "ORDER_ROW_TIMING",
            {
                "ms_from_reset_detected": _ms_between(self.reset_detected_at, self.order_row_parsed_at),
                "ms_from_confirm": _ms_between(self.sell_confirm_clicked_at, self.order_row_parsed_at),
                "order_row_text": self.order_row.raw_text,
            },
        )
        price_ok = self.order_row.price_base_value == self.current_min_price.base_value
        quantity_ok = self.order_row.quantity < self.config.success_quantity_less_than
        self._emit(
            "ORDER_ROW_VERIFIED",
            "Direct SELL first order row was parsed; dynamic table scanning remains disabled.",
            target_id=SELL_ORDER_ROW_TARGET,
            raw_ocr_text=self.order_row.raw_text,
            parsed_price=self.order_row.price_base_value,
            parsed_quantity=self.order_row.quantity,
            metadata={
                "price_equals_current_min_price": price_ok,
                "quantity_less_than_threshold": quantity_ok,
                "threshold": self.config.success_quantity_less_than,
                "dynamic_table_scanning": "disabled",
            },
        )
        if price_ok and quantity_ok:
            self._complete_final_verification("SELL_SUCCESS")
            self._emit("SELL_SUCCESS", "Submitted SELL order matches the reset min price and quantity threshold.", result="success")
            return self._finish(LiveSellState.SUCCESS, True, "sell_success", "SELL order was submitted once and verified successfully.")
        self._complete_final_verification("VERIFICATION_MISMATCH")
        return self._finish(LiveSellState.VERIFICATION_FAILED, False, "verification_mismatch", "SELL was submitted once, but the direct first row did not match the success rule.")

    def _open_and_read_sell_modal(self, *, iteration: int, phase: str, allow_recovery: bool) -> LivePriceRead | None:
        while True:
            self.sell_modal_proven_open = False
            self._click("favorite.sell_open_button")
            value = self._wait_for_sell_price(iteration=iteration, phase=phase)
            if value is not None:
                return value
            self._emit(
                "SELL_WINDOW_OPEN_TIMEOUT_NO_CANCEL",
                "SELL modal readiness timed out before proof; sell.cancel_button was suppressed.",
                target_id=SELL_MIN_PRICE_TARGET,
                result="timeout_no_cancel",
            )
            self.cancel_suppressed_count += 1
            self.blind_cancel_prevented = True
            if not allow_recovery or not self.config.timeout_recovery.enabled:
                return None
            if self.timeout_recovery_count >= self.config.timeout_recovery.max_attempts:
                self._emit("TIMEOUT_RECOVERY_EXHAUSTED", "SELL timeout row-reload recovery attempts were exhausted.", result="exhausted")
                return None
            self.timeout_recovery_count += 1
            self._reload_favorite_rows("sell_window_timeout")
            self._set_state(LiveSellState.OPENING_SELL_WINDOW)

    def _wait_for_sell_price(self, *, iteration: int, phase: str) -> LivePriceRead | None:
        self._set_state(LiveSellState.WAITING_FOR_SELL_WINDOW)
        self._delay_ms(self._effective_delay_ms("after_open_click_ms"))
        started = self.monotonic()
        attempts = 0
        max_attempts = 1 + self.config.ocr_retry_limit
        while attempts < max_attempts and (self.monotonic() - started) * 1000 <= self.config.timing.buy_window_open_timeout_ms:
            self._check_stop()
            self.verifier.verify_window()
            attempts += 1
            fresh_timestamp = self.clock().isoformat()
            self._emit("OCR_READ_STARTED", f"Fresh-frame SELL min-price attempt {attempts}.", target_id=SELL_MIN_PRICE_TARGET)
            value, decision = self.digit_template_decision_reader.read_price(
                iteration=iteration,
                phase=phase,
                fresh_capture_timestamp=fresh_timestamp,
                preprocessing_mode="none",
                robust_fallback=attempts > 1,
            )
            self._emit(
                "DIGIT_TEMPLATE_DECISION",
                "Digit-template SELL min-price result recorded.",
                target_id=SELL_MIN_PRICE_TARGET,
                raw_ocr_text=decision.digit_template_text,
                parsed_price=decision.digit_template_base_value,
                result="accepted" if decision.digit_template_valid else "rejected",
                metadata=decision.to_dict(),
            )
            self._emit(
                "SOURCE_OCR_IGNORED_FOR_MIN_PRICE",
                "Source OCR is disabled for live SELL min-price decisions.",
                target_id=SELL_MIN_PRICE_TARGET,
                metadata={"digit_template_decision_enabled": True, "source_ocr_ran": False},
            )
            if value is not None and value.base_value > 0:
                self.sell_modal_proven_open = True
                self._emit_price("MIN_PRICE_DECISION_READ_ACCEPTED", value, "SELL min-price digit-template read accepted.")
                self._emit_price("SELL_WINDOW_READY", value, "SELL modal is proven open by a valid min-price read.")
                return value
            self._record_failed_price_read(
                iteration=iteration,
                polling_attempt=attempts,
                raw_text=decision.digit_template_text,
                failure_reason=decision.digit_template_failure_reason or "no_valid_min_price",
                metadata={"phase": phase, "decision": decision.to_dict()},
            )
            if attempts < max_attempts:
                self._delay_ms(self._effective_delay_ms("ocr_retry_delay_ms"))
        return None

    def _read_order_row(self) -> LiveOrderRowRead | None:
        modes = ("scale_3x", "grayscale_scale_3x", "none", "grayscale")
        started = self.monotonic()
        for attempt in range(self.config.timing.order_row_ocr_retry_limit):
            if (self.monotonic() - started) * 1000 > self.config.timing.post_submit_verify_timeout_ms:
                break
            self._check_stop()
            self.verifier.verify_window()
            mode = modes[min(attempt, len(modes) - 1)]
            use_split = attempt == self.config.timing.order_row_ocr_retry_limit - 1
            self._emit(
                "OCR_READ_STARTED",
                "Reading the direct SELL first order row for post-submit verification.",
                target_id=SELL_ORDER_ROW_TARGET,
                metadata={
                    "attempt": attempt + 1,
                    "preprocess_mode": mode,
                    "robust_fallback": attempt > 0,
                    "use_split_row_fallback": use_split,
                },
            )
            value = self.ocr_reader.read_order_row(
                preprocessing_mode=mode,
                robust_fallback=attempt > 0,
                use_split_row_fallback=use_split,
            )
            if value is not None:
                self._emit(
                    "ORDER_ROW_READ_ACCEPTED",
                    "Direct SELL first order row OCR was accepted.",
                    target_id=SELL_ORDER_ROW_TARGET,
                    raw_ocr_text=value.raw_text,
                    parsed_price=value.price_base_value,
                    parsed_quantity=value.quantity,
                    result="accepted",
                    metadata={"attempt": attempt + 1, "preprocess_mode": mode},
                )
                return value
            self._emit(
                "ORDER_ROW_READ_FAILED",
                "Direct SELL first order row OCR did not produce a valid row.",
                target_id=SELL_ORDER_ROW_TARGET,
                result="retry" if attempt + 1 < self.config.timing.order_row_ocr_retry_limit else "exhausted",
                metadata={"attempt": attempt + 1, "preprocess_mode": mode},
            )
            if attempt + 1 < self.config.timing.order_row_ocr_retry_limit:
                self._delay_ms(self._effective_delay_ms("order_row_ocr_retry_delay_ms"))
        return None

    def _cancel_proven_modal(self, reason: str) -> None:
        if not self.sell_modal_proven_open:
            self.cancel_suppressed_count += 1
            self.blind_cancel_prevented = True
            self._emit("CANCEL_SUPPRESSED_SELL_WINDOW_NOT_PROVEN", "SELL cancel was suppressed because modal proof is absent.", target_id="sell.cancel_button", result="suppressed", metadata={"reason": reason})
            return
        self._click("sell.cancel_button")
        self.sell_modal_proven_open = False

    def _after_cancel(self, reason: str) -> None:
        self._delay_ms(self._effective_delay_ms("after_cancel_click_ms"))
        if self.config.favorite_page_ready_policy == "delay-only":
            self._emit("FAVORITE_PAGE_READINESS_SKIPPED", "Favorite readiness skipped by configured delay-only policy.", result="skipped", metadata={"reason": reason})
            return
        self._set_state(LiveSellState.WAITING_FOR_FAVORITE_PAGE)
        if not self._wait_for_favorite_page(self.config.timing.favorite_page_timeout_ms):
            raise LiveBuyWorkflowError("Favorite page readiness was not established after SELL cancel.")

    def _wait_for_favorite_page(self, timeout_ms: int) -> bool:
        started = self.monotonic()
        while (self.monotonic() - started) * 1000 <= timeout_ms:
            self._check_stop()
            if self.verifier.favorite_page_ready():
                return True
            self._delay_ms(max(10, min(100, self.config.timing.loop_delay_ms or 10)))
        return False

    def _reload_favorite_rows(self, reason: str) -> None:
        self._set_state(LiveSellState.TIMEOUT_OR_ROW_RELOAD_RECOVERY)
        self.last_timeout_recovery_reason = reason
        anchor = self.config.timeout_recovery.anchor_target_id
        target = self.config.row_target_id
        self.verifier.verify_window()
        self._click(anchor)
        self._delay_ms(self.config.timing.timeout_recovery_anchor_row_delay_ms)
        if anchor != target:
            self._click(target)
            target_delay = self.config.timing.timeout_recovery_target_row_delay_ms
            self._delay_ms(target_delay if target_delay is not None else self.config.timing.after_row_select_ms)
        self._emit("TIMEOUT_RECOVERY_COMPLETED", "Favorite row reload completed through semantic targets.", metadata={"reason": reason, "anchor": anchor, "target": target})

    def _validate_reset_candidate(self, current: LivePriceRead) -> dict[str, Any]:
        if self.last_min_price is None:
            raise LiveBuyWorkflowError("SELL reset validation requires LastMinPrice.")
        ratio = current.base_value / self.last_min_price.base_value
        self.reset_ratio = ratio
        minimum = self.config.reset_ratio_min
        maximum = self.config.reset_ratio_max
        valid = bool(
            current.base_value > 0
            and current.base_value != self.last_min_price.base_value
            and minimum is not None
            and maximum is not None
            and minimum <= ratio <= maximum
        )
        self.reset_candidate_valid = valid
        self.reset_candidate_reject_reason = None if valid else "ratio_out_of_bounds_or_invalid"
        return {
            "valid": valid,
            "reject_reason": self.reset_candidate_reject_reason,
            "reset_ratio": ratio,
            "reset_ratio_min": minimum,
            "reset_ratio_max": maximum,
            "LastMinPrice": self.last_min_price.to_dict(),
            "CurrentMinPrice": current.to_dict(),
        }

    def _check_monitoring_limits(self, elapsed_ms: int) -> LiveSellResult | None:
        if self._reset_window_expired():
            self.reset_window_expired = True
            return self._finish(LiveSellState.STOPPED, True, "reset_window_expired", "SELL reset window expired before detection; no submit was attempted.")
        if self.config.timing.max_iterations > 0 and self.iteration >= self.config.timing.max_iterations:
            return self._finish(LiveSellState.STOPPED, self.config.mode != LiveSellMode.EXECUTE, "max_iterations", "SELL monitoring reached its iteration limit before submit.")
        if self.config.timing.max_monitor_seconds > 0 and elapsed_ms >= self.config.timing.max_monitor_seconds * 1000:
            self._set_state(LiveSellState.MONITOR_TIMEOUT)
            return self._finish(LiveSellState.STOPPED, self.config.mode != LiveSellMode.EXECUTE, "max_monitor_timeout", "SELL monitoring reached its time limit before submit.")
        return None

    def _wait_for_start(self) -> None:
        self._set_state(LiveSellState.WAITING_FOR_START)
        now = self.clock()
        reset, start_at = self.config.schedule.resolve(now)
        if self.config.schedule.is_too_late(now, reset):
            raise LiveBuyWorkflowError("Configured SELL reset time is beyond the late-start grace period.")
        while self.clock() < start_at:
            self._check_stop()
            self.sleeper(min(0.25, max(0.01, (start_at - self.clock()).total_seconds())))

    def _wait_for_foreground(self) -> None:
        self._set_state(LiveSellState.WAITING_FOR_GAME_FOREGROUND)
        initial = self.verifier.arm_for_foreground_handoff(favorite_row_target=self.config.row_target_id)
        started = self.monotonic()
        stable_since: float | None = None
        while True:
            self._check_stop()
            now = self.monotonic()
            if (now - started) * 1000 > self.config.timing.foreground_acquire_timeout_ms:
                raise LiveBuyWorkflowError("Timed out waiting for the armed FC Online window; no SELL click was executed.")
            snapshot = self.verifier.verify_armed_window_for_handoff()
            if snapshot.foreground:
                stable_since = stable_since or now
            else:
                stable_since = None
            stable_ms = int((now - stable_since) * 1000) if stable_since is not None else 0
            self._emit("FOREGROUND_POLL", "SELL foreground handoff poll.", metadata={"armed_hwnd": initial.candidate.hwnd, "stable_elapsed_ms": stable_ms})
            if snapshot.foreground and stable_ms >= self.config.timing.foreground_stable_ms:
                self._set_state(LiveSellState.GAME_FOREGROUND_ACQUIRED)
                return
            self._delay_ms(self.config.timing.foreground_poll_ms)

    def _wait_until_reset_window(self) -> bool:
        while True:
            now = self.clock()
            start_at, end_at = self._reset_window_bounds(now)
            if now > end_at:
                return True
            if now >= start_at:
                return False
            self._check_stop()
            self.sleeper(min(0.25, max(0.01, (start_at - now).total_seconds())))

    def _reset_window_expired(self) -> bool:
        if not self.config.reset_window_enabled:
            return False
        _, end_at = self._reset_window_bounds(self.clock())
        return self.clock() > end_at

    def _reset_window_bounds(self, now: datetime) -> tuple[datetime, datetime]:
        start_time = datetime_time.fromisoformat(self.config.reset_window_start or "")
        end_time = datetime_time.fromisoformat(self.config.reset_window_end or "")
        start_at = datetime.combine(now.date(), start_time, tzinfo=now.tzinfo)
        end_at = datetime.combine(now.date(), end_time, tzinfo=now.tzinfo)
        if end_at <= start_at:
            end_at += timedelta(days=1)
            if now < start_at and now.time() <= end_time:
                start_at -= timedelta(days=1)
                end_at -= timedelta(days=1)
        return start_at, end_at

    def _validate_timeout_anchor(self) -> None:
        if not self.config.timeout_recovery.enabled:
            return
        finding = next(
            (
                item
                for item in self.verifier.profile.validate_profile().findings
                if item.category == "click_target" and item.target_id == self.config.timeout_recovery.anchor_target_id
            ),
            None,
        )
        if finding is None or not finding.valid or finding.status != "ready":
            raise LiveBuyWorkflowError("SELL timeout recovery anchor row is not READY.")

    def _select_adaptive_pacing_for_iteration(self) -> None:
        previous = self.adaptive_pacing_current_mode
        mode = self.config.adaptive_pacing.mode_for_iteration(self.iteration)
        self.adaptive_pacing_current_mode = mode
        if mode == "slow":
            self.adaptive_pacing_slow_iteration_count += 1
        else:
            self.adaptive_pacing_fast_iteration_count += 1
        if not self.config.adaptive_pacing.enabled:
            return
        if mode == "slow" and previous != "slow":
            self._emit("ADAPTIVE_PACING_SLOW_STARTED", "SELL adaptive pacing entered slow iterations.", result="slow", metadata=self._adaptive_pacing_metadata())
        elif mode == "fast" and previous == "slow":
            self._emit("ADAPTIVE_PACING_SLOW_ENDED", "SELL adaptive pacing returned to fast iterations.", result="fast", metadata=self._adaptive_pacing_metadata())
        self._emit(
            "ADAPTIVE_PACING_MODE_SELECTED",
            f"SELL adaptive pacing selected {mode} timing for iteration {self.iteration}.",
            result=mode,
            metadata=self._adaptive_pacing_metadata(),
        )
        self._emit(
            "ADAPTIVE_PACING_EFFECTIVE_TIMINGS",
            "SELL adaptive pacing effective delays recorded.",
            result=mode,
            metadata=self._effective_timing_metadata(),
        )

    def _adaptive_pacing_metadata(self) -> dict[str, Any]:
        return {
            **self.config.adaptive_pacing.to_dict(),
            "current_mode": self.adaptive_pacing_current_mode,
            "iteration": self.iteration,
            "fast_iteration_count": self.adaptive_pacing_fast_iteration_count,
            "slow_iteration_count": self.adaptive_pacing_slow_iteration_count,
        }

    def _effective_timing_metadata(self) -> dict[str, Any]:
        names = (
            "after_open_click_ms",
            "after_cancel_click_ms",
            "after_max_price_click_ms",
            "after_confirm_click_ms",
            "post_submit_reopen_delay_ms",
            "post_submit_verify_poll_ms",
            "order_row_ocr_retry_delay_ms",
            "ocr_retry_delay_ms",
            "loop_delay_ms",
            "after_row_select_ms",
        )
        return {
            **{name: self._effective_delay_ms(name) for name in names},
            "mode": self.adaptive_pacing_current_mode,
            "multiplier": self.config.adaptive_pacing.multiplier if self.adaptive_pacing_current_mode == "slow" else 1.0,
        }

    def _record_baseline_price(self, value: LivePriceRead) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_baseline(value)
        self._emit("MIN_PRICE_BASELINE_RECORDED", "Baseline SELL min price was written to the price-read journal.", target_id=value.target_id, raw_ocr_text=value.raw_text, parsed_price=value.base_value, metadata=record.to_dict())

    def _record_current_price(
        self,
        value: LivePriceRead,
        *,
        comparison_result: str,
        elapsed_monitor_ms: int,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if self.price_journal is None or self.last_min_price is None:
            return
        record = self.price_journal.record_current(
            value=value,
            last_value=self.last_min_price,
            iteration=self.iteration,
            elapsed_monitor_ms=elapsed_monitor_ms,
            comparison_result=comparison_result,
            submission_attempted=self.guard.submission_attempted,
            confirmation_click_count=self.guard.confirmation_click_count,
            metadata=metadata,
        )
        self._emit("MIN_PRICE_READ_RECORDED", "Current SELL min price was written to the price-read journal.", target_id=value.target_id, raw_ocr_text=value.raw_text, parsed_price=value.base_value, result=comparison_result, metadata=record.to_dict())

    def _record_failed_price_read(
        self,
        *,
        iteration: int,
        polling_attempt: int,
        raw_text: str | None,
        failure_reason: str,
        metadata: dict[str, Any],
    ) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_failed_attempt(
            iteration=iteration,
            polling_attempt=polling_attempt,
            raw_text=raw_text,
            failure_reason=failure_reason,
            metadata=metadata,
        )
        self._emit("MIN_PRICE_READ_FAILED", "A SELL min-price OCR readiness attempt failed.", target_id=SELL_MIN_PRICE_TARGET, raw_ocr_text=raw_text, result=failure_reason, metadata=record.to_dict())

    def _record_min_price_selection(self, record_type: str) -> None:
        if self.price_journal is None or self.current_min_price is None:
            return
        record = self.price_journal.record_selection(
            record_type=record_type,
            value=self.current_min_price,
            iteration=self.iteration,
            selection_attempted=self.reset_selection_guard.selection_attempted,
            selection_click_count=self.reset_selection_guard.selection_click_count,
            submission_attempted=self.guard.submission_attempted,
            confirmation_click_count=self.guard.confirmation_click_count,
        )
        self._flush_or_defer(
            f"SELL price-read journal recorded {record_type}.",
            metadata=record.to_dict(),
        )

    def _record_reset_timing_started(self, validation: dict[str, Any]) -> None:
        self._record_timing(
            "RESET_TIMING_STARTED",
            {
                "CurrentMinPrice": self.current_min_price.raw_text if self.current_min_price else None,
                "LastMinPrice": self.last_min_price.raw_text if self.last_min_price else None,
                "reset_ratio": validation.get("reset_ratio"),
            },
        )

    def _record_reset_candidate_timing(self) -> None:
        self._record_timing(
            "RESET_CANDIDATE_TIMING",
            {
                "ms_from_reset_detected": _ms_between(self.reset_detected_at, self.reset_candidate_validated_at),
                "reset_candidate_valid": self.reset_candidate_valid,
                "reset_candidate_reject_reason": self.reset_candidate_reject_reason,
            },
        )

    def _record_timing(self, record_type: str, metadata: dict[str, Any]) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_timing(record_type=record_type, iteration=self.iteration, metadata=metadata)
        self._flush_or_defer(f"SELL price-read journal recorded {record_type}.", metadata=record.to_dict())

    def _flush_or_defer(self, message: str, *, metadata: dict[str, Any] | None = None) -> None:
        if self._submit_fast_defer_noncritical_flush_active:
            self._emit("SUBMIT_FAST_NONCRITICAL_FLUSH_DEFERRED", message, result="deferred", metadata=metadata)
            return
        self._emit("PRICE_READ_JOURNAL_FLUSHED", message, metadata=metadata)

    def _begin_submit_fast_noncritical_flush_deferral(self) -> None:
        if not self.config.submit_fast_path.defer_noncritical_flush:
            return
        self._submit_fast_defer_noncritical_flush_active = True
        if self.price_journal is not None:
            self.price_journal.defer_flushes()

    def _finish_submit_fast_noncritical_flush_deferral(self) -> None:
        if not self.config.submit_fast_path.defer_noncritical_flush:
            self.recorder.flush()
            return
        self._mark_submit_fast_timing("deferred_flush_started", "SUBMIT_FAST_DEFERRED_FLUSH_STARTED", "SELL deferred flush started after SELL_CONFIRM_CLICKED.", target_id="sell.confirm_button")
        if self.price_journal is not None:
            self.price_journal.resume_flushes(flush=True)
        self._submit_fast_defer_noncritical_flush_active = False
        self.recorder.flush()
        self._mark_submit_fast_timing("deferred_flush_completed", "SUBMIT_FAST_DEFERRED_FLUSH_COMPLETED", "SELL deferred flush completed after SELL_CONFIRM_CLICKED.", target_id="sell.confirm_button")
        self.recorder.flush()

    def _mark_submit_fast_timing(
        self,
        key: str,
        event_type: str,
        message: str,
        *,
        target_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self._set_submit_fast_time(key)
        combined = deepcopy(metadata or {})
        combined.update(self._submit_fast_timing_metadata())
        self._emit(event_type, message, target_id=target_id, metadata=combined)

    def _set_submit_fast_time(self, key: str, *, timestamp: datetime | None = None) -> None:
        if not self.config.submit_fast_path.enabled:
            return
        self.submit_fast_times[key] = timestamp or self.clock()
        if key not in self.submit_fast_monotonic_times:
            self.submit_fast_monotonic_times[key] = self.monotonic()

    def _submit_fast_timing_metadata(self) -> dict[str, Any]:
        wait_ms = self._submit_fast_after_min_price_click_delay_ms()
        times = self.submit_fast_times
        return {
            "SubmitFastPathEnabled": self.config.submit_fast_path.enabled,
            "SubmitFastAfterMinPriceClickMs": wait_ms if self.config.submit_fast_path.enabled else None,
            "SubmitFastForceFastTiming": self.config.submit_fast_path.force_fast_timing,
            "SubmitFastDeferredFlushEnabled": self.config.submit_fast_path.defer_noncritical_flush,
            "SubmitFastSkipConfirmButtonReady": self.config.submit_fast_path.skip_confirm_button_ready,
            "SubmitFastConfirmButtonReadySkipped": "confirm_button_ready_skipped" in times,
            "SubmitFastReadinessSkipUnder50msAcknowledged": self.config.submit_fast_path.allow_readiness_skip_under_50ms,
            "SubmitFastStaticPrecheckReadyAt": _iso(times.get("static_precheck_ready")),
            "SubmitFastPathStartedAt": _iso(times.get("path_started")),
            "SubmitFastMinPriceClickRequestedAt": _iso(times.get("min_price_click_requested")),
            "SubmitFastMinPriceClickExecutedAt": _iso(times.get("min_price_click_executed")),
            "SubmitFastAfterMinPriceWaitStartedAt": _iso(times.get("after_min_price_wait_started")),
            "SubmitFastAfterMinPriceWaitCompletedAt": _iso(times.get("after_min_price_wait_completed")),
            "SubmitFastDynamicPrecheckStartedAt": _iso(times.get("dynamic_precheck_started")),
            "SubmitFastConfirmButtonReadyStartedAt": _iso(times.get("confirm_button_ready_started")),
            "SubmitFastConfirmButtonReadyPassedAt": _iso(times.get("confirm_button_ready_passed")),
            "SubmitFastConfirmResolveStartedAt": _iso(times.get("confirm_resolve_started")),
            "SubmitFastConfirmResolveCompletedAt": _iso(times.get("confirm_resolve_completed")),
            "SubmitFastSubmissionIntentStartedAt": _iso(times.get("submission_intent_started")),
            "SubmitFastSubmissionIntentRecordedAt": _iso(times.get("submission_intent_recorded")),
            "SubmitFastPreConfirmFlushStartedAt": _iso(times.get("pre_confirm_flush_started")),
            "SubmitFastPreConfirmFlushCompletedAt": _iso(times.get("pre_confirm_flush_completed")),
            "SubmitFastConfirmClickRequestedAt": _iso(times.get("confirm_click_requested")),
            "SubmitFastConfirmClickedAt": _iso(times.get("confirm_clicked")),
            "SubmitFastDeferredFlushStartedAt": _iso(times.get("deferred_flush_started")),
            "SubmitFastDeferredFlushCompletedAt": _iso(times.get("deferred_flush_completed")),
            "MsResetDetectedToSubmitFastPathStarted": _ms_between(self.reset_detected_at, times.get("path_started")),
            "MsResetDetectedToSubmitFastMinPriceClickExecuted": _ms_between(
                self.reset_detected_at,
                times.get("min_price_click_executed"),
            ),
            "MsSubmitFastMinPriceClickToWaitCompleted": _duration_ms(
                self.submit_fast_monotonic_times,
                "min_price_click_executed",
                "after_min_price_wait_completed",
            ),
            "MsSubmitFastWaitCompletedToDynamicPrecheckStarted": _duration_ms(
                self.submit_fast_monotonic_times,
                "after_min_price_wait_completed",
                "dynamic_precheck_started",
            ),
            "MsSubmitFastMinPriceClickToConfirmClicked": _duration_ms(self.submit_fast_monotonic_times, "min_price_click_executed", "confirm_clicked"),
            "MsSubmitFastResetDetectedToConfirmClicked": _ms_between(self.reset_detected_at, times.get("confirm_clicked")),
            "MsSubmitFastDynamicPrecheckDuration": _duration_ms(self.submit_fast_monotonic_times, "dynamic_precheck_started", "confirm_resolve_completed"),
            "MsSubmitFastConfirmButtonReadyDuration": _duration_ms(self.submit_fast_monotonic_times, "confirm_button_ready_started", "confirm_button_ready_passed"),
            "MsSubmitFastConfirmResolveDuration": _duration_ms(self.submit_fast_monotonic_times, "confirm_resolve_started", "confirm_resolve_completed"),
            "MsSubmitFastSubmissionIntentDuration": _duration_ms(
                self.submit_fast_monotonic_times,
                "submission_intent_started",
                "submission_intent_recorded",
            ),
            "MsSubmitFastPreConfirmFlushDuration": _duration_ms(
                self.submit_fast_monotonic_times,
                "pre_confirm_flush_started",
                "pre_confirm_flush_completed",
            ),
            "MsSubmitFastConfirmClickDuration": _duration_ms(
                self.submit_fast_monotonic_times,
                "confirm_click_requested",
                "confirm_clicked",
            ),
        }

    def _submit_fast_after_min_price_click_delay_ms(self) -> int:
        configured = self.config.submit_fast_path.after_max_price_click_ms
        if configured is not None:
            return int(configured)
        if self.config.submit_fast_path.force_fast_timing:
            return int(self.config.timing.after_max_price_click_ms)
        return self._effective_delay_ms("after_max_price_click_ms")

    def _complete_final_verification(self, result: str) -> None:
        self.final_verification_result = result
        self.final_verification_at = self.clock()
        self._record_timing(
            "FINAL_VERIFICATION_TIMING",
            {"result": result, "ms_from_reset_detected": _ms_between(self.reset_detected_at, self.final_verification_at)},
        )

    def _effective_delay_ms(self, name: str) -> int:
        value = getattr(self.config.timing, name)
        if value is None:
            return 0
        if name == "after_row_select_ms" and not self.config.adaptive_pacing.include_row_select:
            return int(value)
        if not self.config.adaptive_pacing.enabled or self.adaptive_pacing_current_mode != "slow":
            return int(value)
        return int(round(value * self.config.adaptive_pacing.multiplier))

    def _click(self, target_id: str) -> None:
        self._check_stop()
        self.clicks.click(
            target_id,
            state=self.state,
            iteration=self.iteration,
            last_price=self.last_min_price.base_value if self.last_min_price else None,
            current_price=self.current_min_price.base_value if self.current_min_price else None,
        )

    def _delay_ms(self, milliseconds: int) -> None:
        self._check_stop()
        self.sleeper(milliseconds / 1000.0)

    def _check_stop(self) -> None:
        if self.stop_requested() or not self.action_executor.safety_controller.can_execute_action():
            raise LiveBuyWorkflowError("Stop or emergency-stop state blocks further SELL actions.")

    def _set_state(self, state: LiveSellState) -> None:
        if state == self.state:
            return
        allowed = _ALLOWED_TRANSITIONS.get(self.state, set())
        if state not in allowed:
            raise LiveBuyWorkflowError(
                f"Invalid live SELL state transition: {self.state.value} -> {state.value}."
            )
        self.state = state
        self.state_history.append(state)

    def _emit_price(self, event_type: str, value: LivePriceRead, message: str, *, metadata: dict[str, Any] | None = None) -> None:
        self._emit(event_type, message, target_id=value.target_id, raw_ocr_text=value.raw_text, parsed_price=value.base_value, metadata=metadata)

    def _emit(
        self,
        event_type: str,
        message: str,
        *,
        target_id: str | None = None,
        raw_ocr_text: str | None = None,
        parsed_price: int | None = None,
        parsed_quantity: int | None = None,
        result: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.recorder.record(
            LiveSellEvent(
                run_id=self.run_id,
                timestamp=self.clock(),
                monotonic_timestamp=self.monotonic(),
                mode=self.config.mode.value,
                state=self.state.value,
                iteration=self.iteration,
                event_type=event_type,
                target_id=target_id,
                raw_ocr_text=raw_ocr_text,
                parsed_price=parsed_price,
                parsed_quantity=parsed_quantity,
                last_min_price=self.last_min_price.base_value if self.last_min_price else None,
                current_min_price=self.current_min_price.base_value if self.current_min_price else None,
                submission_attempted=self.guard.submission_attempted,
                confirmation_click_count=self.guard.confirmation_click_count,
                message=message,
                result=result,
                diagnostic_only=self.config.mode != LiveSellMode.EXECUTE,
                real_action=self.config.enable_real_actions,
                metadata=metadata or {},
            )
        )

    def _finish(
        self,
        state: LiveSellState,
        success: bool,
        stop_reason: str,
        message: str,
    ) -> LiveSellResult:
        if state != self.state:
            if state not in _TERMINAL_STATES:
                raise LiveBuyWorkflowError(f"Cannot finish in non-terminal SELL state {state.value}.")
            self.state = state
            self.state_history.append(state)
        if self._submit_fast_defer_noncritical_flush_active:
            if self.price_journal is not None:
                self.price_journal.resume_flushes(flush=True)
            self._submit_fast_defer_noncritical_flush_active = False
            self.recorder.flush()
        if self.action_executor.safety_controller.can_execute_action():
            self.action_executor.safety_controller.stop(
                reason=stop_reason,
                metadata={"run_id": self.run_id, "final_state": state.value, "workflow": "sell"},
            )
        price_read_summary = self._write_price_journal_summary(
            final_result=self.final_verification_result or state.value,
            stop_reason=stop_reason,
        )
        self._emit("WORKFLOW_FINISHED", message, result=state.value)
        return LiveSellResult(
            run_id=self.run_id,
            final_state=state,
            success=success,
            stop_reason=stop_reason,
            message=message,
            last_min_price=self.last_min_price.base_value if self.last_min_price else None,
            current_min_price=self.current_min_price.base_value if self.current_min_price else None,
            iteration=self.iteration,
            submission_guard=self.guard.to_dict(),
            reset_price_selection_guard=self.reset_selection_guard.to_dict(),
            events=tuple(self.recorder.events),
            metadata={
                "config": self.config.to_dict(),
                "state_history": [item.value for item in self.state_history],
                "price_read_summary": price_read_summary,
                "reset_window": self._reset_window_metadata(),
                "timeout_recovery": self._timeout_recovery_metadata(),
                "adaptive_pacing": self._adaptive_pacing_metadata(),
                "submit_fast_timing": self._submit_fast_timing_metadata(),
                "submit_timing": self._submit_timing_metadata(),
            },
        )

    def _write_price_journal_summary(self, *, final_result: str, stop_reason: str) -> dict[str, Any] | None:
        if self.price_journal is None:
            return None
        summary = self.price_journal.write_summary(
            workflow_stopped_at=self.clock(),
            metrics={
                "monitoring_started_at": _iso(self.monitoring_started_at),
                "baseline_raw": self.last_min_price.raw_text if self.last_min_price else None,
                "baseline_base_value": self.last_min_price.base_value if self.last_min_price else None,
                "last_current_raw": self.current_min_price.raw_text if self.current_min_price else None,
                "last_current_base_value": self.current_min_price.base_value if self.current_min_price else None,
                "total_iterations": self.iteration,
                "reset_detected": self.reset_detected_at is not None,
                "reset_detected_at": _iso(self.reset_detected_at),
                "reset_iteration": self.reset_iteration,
                "reset_ratio": self.reset_ratio,
                "reset_ratio_min": self.config.reset_ratio_min,
                "reset_ratio_max": self.config.reset_ratio_max,
                "reset_candidate_valid": self.reset_candidate_valid,
                "reset_candidate_reject_reason": self.reset_candidate_reject_reason,
                "reset_window_active": self.config.reset_window_enabled,
                "reset_window_expired": self.reset_window_expired,
                "stop_reason": stop_reason,
                "final_result": final_result,
                "selected_price_raw": self.current_min_price.raw_text if self.reset_selection_guard.selection_click_count and self.current_min_price else None,
                "selected_price_base_value": self.reset_selection_guard.selected_price,
                "min_price_click_count": self.reset_selection_guard.selection_click_count,
                "submission_attempted": self.guard.submission_attempted,
                "confirmation_click_count": self.guard.confirmation_click_count,
                "sell_confirm_clicked": self.guard.confirmation_click_count > 0,
                "post_submit_verification_attempted": self.post_submit_verification_attempted,
                "order_row_text": self.order_row.raw_text if self.order_row else None,
                "order_row_price_base_value": self.order_row.price_base_value if self.order_row else None,
                "order_row_quantity": self.order_row.quantity if self.order_row else None,
                "success_quantity_less_than": self.config.success_quantity_less_than,
                "final_verification_result": self.final_verification_result,
                **self._timeout_recovery_metadata(),
                "adaptive_pacing": self._adaptive_pacing_metadata(),
                "submit_timing": self._submit_timing_metadata(),
                "submit_fast_timing": self._submit_fast_timing_metadata(),
            },
        )
        data = summary.to_dict()
        self._emit("PRICE_READ_SUMMARY_WRITTEN", "SELL price-read journal summary was written.", metadata=data)
        return data

    def _reset_window_metadata(self) -> dict[str, Any]:
        return {
            "reset_window_start": self.config.reset_window_start,
            "reset_window_end": self.config.reset_window_end,
            "reset_window_active": self.config.reset_window_enabled,
            "reset_window_expired": self.reset_window_expired,
            "iteration_cap_enabled": self.config.timing.max_iterations > 0,
            "monitor_seconds_cap_enabled": self.config.timing.max_monitor_seconds > 0,
            "total_iterations": self.iteration,
            "total_price_reads": self.price_journal.read_sequence if self.price_journal else None,
        }

    def _timeout_recovery_metadata(self) -> dict[str, Any]:
        target_delay = self.config.timing.timeout_recovery_target_row_delay_ms
        if target_delay is None:
            target_delay = self._effective_delay_ms("after_row_select_ms")
        return {
            "timeout_recovery_policy": self.config.timeout_recovery.policy,
            "timeout_recovery_count": self.timeout_recovery_count,
            "timeout_recovery_max_attempts": self.config.timeout_recovery.max_attempts,
            "timeout_recovery_anchor_row": self.config.timeout_recovery.anchor_target_id,
            "timeout_recovery_target_row": self.config.row_target_id,
            "timeout_recovery_anchor_row_delay_ms": self.config.timing.timeout_recovery_anchor_row_delay_ms,
            "timeout_recovery_target_row_delay_ms": target_delay,
            "cancel_suppressed_count": self.cancel_suppressed_count,
            "blind_cancel_prevented": self.blind_cancel_prevented,
            "last_timeout_recovery_reason": self.last_timeout_recovery_reason,
            "rejected_reset_recovery_count": self.rejected_reset_recovery_count,
            "last_reset_candidate_reject_reason": self.reset_candidate_reject_reason,
            "row_reload_on_reset_candidate_rejected": self.config.row_reload_on_reset_candidate_rejected,
        }

    def _submit_timing_metadata(self) -> dict[str, Any]:
        return {
            "reset_detected_at": _iso(self.reset_detected_at),
            "reset_candidate_validated_at": _iso(self.reset_candidate_validated_at),
            "min_price_click_intent_at": _iso(self.min_price_click_intent_at),
            "min_price_clicked_at": _iso(self.min_price_clicked_at),
            "submission_precheck_passed_at": _iso(self.submission_precheck_passed_at),
            "submission_intent_recorded_at": _iso(self.submission_intent_recorded_at),
            "sell_confirm_clicked_at": _iso(self.sell_confirm_clicked_at),
            "order_row_read_started_at": _iso(self.order_row_read_started_at),
            "order_row_parsed_at": _iso(self.order_row_parsed_at),
            "final_verification_at": _iso(self.final_verification_at),
            "ms_reset_detected_to_min_price_click": _ms_between(self.reset_detected_at, self.min_price_clicked_at),
            "ms_reset_detected_to_sell_confirm_click": _ms_between(self.reset_detected_at, self.sell_confirm_clicked_at),
            "ms_reset_detected_to_order_row_read_started": _ms_between(self.reset_detected_at, self.order_row_read_started_at),
            "ms_reset_detected_to_order_row_parsed": _ms_between(self.reset_detected_at, self.order_row_parsed_at),
            "ms_reset_detected_to_final_verification": _ms_between(self.reset_detected_at, self.final_verification_at),
            "ms_min_price_click_to_sell_confirm_click": _ms_between(self.min_price_clicked_at, self.sell_confirm_clicked_at),
            "ms_sell_confirm_click_to_order_row_parsed": _ms_between(self.sell_confirm_clicked_at, self.order_row_parsed_at),
        }


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _ms_between(start: datetime | None, end: datetime | None) -> int | None:
    if start is None or end is None:
        return None
    return max(0, int(round((end - start).total_seconds() * 1000)))


def _duration_ms(values: dict[str, float], start_key: str, end_key: str) -> int | None:
    start = values.get(start_key)
    end = values.get(end_key)
    if start is None or end is None:
        return None
    return max(0, int(round((end - start) * 1000)))
