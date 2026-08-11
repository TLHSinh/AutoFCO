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
from fc_auto.workflow.buy_state_verifier import BuyStateVerifier, ResolvedSemanticClick
from fc_auto.workflow.buy_price_read_journal import BuyPriceReadJournal
from fc_auto.workflow.digit_template_shadow import DigitTemplateShadowRead, DigitTemplateShadowService
from fc_auto.workflow.live_buy_models import (
    AdaptivePacingConfig,
    BuySubmissionGuard,
    CONFIRM_SUBMIT_TOKEN,
    LiveBuyConfig,
    LiveBuyEvent,
    LiveBuyMode,
    LiveBuyResult,
    LiveBuyState,
    LiveBuyWorkflowError,
    LiveOrderRowRead,
    LivePriceRead,
    ResetPriceSelectionGuard,
    SubmitFastPathConfig,
    TRUSTED_MAX_PRICE_CLICK_TOKEN,
    TimeoutRecoveryConfig,
)


BUY_MAX_PRICE_TARGET = "buy.max_price"
BUY_PRICE_INPUT_TARGET = "buy.price_input"
BUY_ORDER_ROW_TARGET = "buy.order_table_last_row"

_TERMINAL_STATES = frozenset(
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

_ALLOWED_TRANSITIONS = {
    LiveBuyState.WAITING_FOR_START: {
        LiveBuyState.ARMING,
        LiveBuyState.WAITING_FOR_GAME_FOREGROUND,
        LiveBuyState.VERIFYING_WINDOW,
    },
    LiveBuyState.ARMING: {LiveBuyState.WAITING_FOR_START},
    LiveBuyState.WAITING_FOR_GAME_FOREGROUND: {LiveBuyState.GAME_FOREGROUND_ACQUIRED},
    LiveBuyState.GAME_FOREGROUND_ACQUIRED: {LiveBuyState.VERIFYING_WINDOW},
    LiveBuyState.VERIFYING_WINDOW: {LiveBuyState.SELECTING_PLAYER},
    LiveBuyState.SELECTING_PLAYER: {LiveBuyState.WAITING_FOR_PLAYER_SELECTION},
    LiveBuyState.WAITING_FOR_PLAYER_SELECTION: {LiveBuyState.OPENING_INITIAL_BUY_WINDOW},
    LiveBuyState.OPENING_INITIAL_BUY_WINDOW: {LiveBuyState.WAITING_FOR_BUY_WINDOW},
    LiveBuyState.WAITING_FOR_BUY_WINDOW: {
        LiveBuyState.READING_BASELINE_PRICE,
        LiveBuyState.READING_CURRENT_PRICE,
        LiveBuyState.CLOSING_BUY_WINDOW,
        LiveBuyState.TIMEOUT_OR_ROW_RELOAD_RECOVERY,
        LiveBuyState.VERIFYING_ORDER_ROW,
    },
    LiveBuyState.READING_BASELINE_PRICE: {LiveBuyState.CLOSING_INITIAL_BUY_WINDOW},
    LiveBuyState.CLOSING_INITIAL_BUY_WINDOW: {
        LiveBuyState.WAITING_FOR_FAVORITE_PAGE,
        LiveBuyState.MONITORING_RESET,
    },
    LiveBuyState.MONITORING_RESET: {LiveBuyState.OPENING_BUY_WINDOW},
    LiveBuyState.OPENING_BUY_WINDOW: {LiveBuyState.WAITING_FOR_BUY_WINDOW},
    LiveBuyState.READING_CURRENT_PRICE: {LiveBuyState.COMPARING_PRICE},
    LiveBuyState.COMPARING_PRICE: {
        LiveBuyState.NO_RESET,
        LiveBuyState.RESET_DETECTED,
        LiveBuyState.RESET_CANDIDATE_REJECTED,
    },
    LiveBuyState.NO_RESET: {LiveBuyState.CLOSING_BUY_WINDOW},
    LiveBuyState.RESET_CANDIDATE_REJECTED: {LiveBuyState.CLOSING_BUY_WINDOW},
    LiveBuyState.CLOSING_BUY_WINDOW: {
        LiveBuyState.BUY_CLOSED,
        LiveBuyState.WAITING_FOR_FAVORITE_PAGE,
        LiveBuyState.MONITORING_RESET,
        LiveBuyState.TIMEOUT_OR_ROW_RELOAD_RECOVERY,
    },
    LiveBuyState.BUY_CLOSED: {
        LiveBuyState.WAITING_FOR_FAVORITE_PAGE,
        LiveBuyState.MONITORING_RESET,
        LiveBuyState.TIMEOUT_OR_ROW_RELOAD_RECOVERY,
    },
    LiveBuyState.TIMEOUT_OR_ROW_RELOAD_RECOVERY: {LiveBuyState.MONITORING_RESET},
    LiveBuyState.RESET_DETECTED: {
        LiveBuyState.MONITOR_TEST_COMPLETED,
        LiveBuyState.SELECTING_NEW_MAX_PRICE,
    },
    LiveBuyState.MONITOR_TEST_COMPLETED: set(),
    LiveBuyState.MONITOR_TIMEOUT: set(),
    LiveBuyState.SELECTING_NEW_MAX_PRICE: {
        LiveBuyState.WAITING_FOR_PRICE_INPUT,
        LiveBuyState.VERIFYING_PRICE_INPUT,
        LiveBuyState.RESET_PRICE_TEST_COMPLETED,
        LiveBuyState.SUBMITTING_BUY_ONCE,
    },
    LiveBuyState.WAITING_FOR_PRICE_INPUT: {LiveBuyState.VERIFYING_PRICE_INPUT},
    LiveBuyState.VERIFYING_PRICE_INPUT: {
        LiveBuyState.SUBMITTING_BUY_ONCE,
        LiveBuyState.RESET_PRICE_TEST_COMPLETED,
        LiveBuyState.RESET_PRICE_TEST_FAILED,
    },
    LiveBuyState.RESET_PRICE_TEST_COMPLETED: set(),
    LiveBuyState.RESET_PRICE_TEST_FAILED: set(),
    LiveBuyState.SUBMITTING_BUY_ONCE: {LiveBuyState.WAITING_FOR_FAVORITE_PAGE},
    LiveBuyState.WAITING_FOR_FAVORITE_PAGE: {
        LiveBuyState.MONITORING_RESET,
        LiveBuyState.REOPENING_BUY_FOR_VERIFICATION,
        LiveBuyState.TIMEOUT_OR_ROW_RELOAD_RECOVERY,
    },
    LiveBuyState.REOPENING_BUY_FOR_VERIFICATION: {
        LiveBuyState.WAITING_FOR_BUY_WINDOW,
        LiveBuyState.VERIFYING_ORDER_ROW,
    },
    LiveBuyState.VERIFYING_ORDER_ROW: set(),
}


@dataclass(frozen=True, slots=True)
class _ResetWindowBounds:
    start_at: datetime
    end_at: datetime

    def to_dict(self) -> dict[str, str]:
        return {"start_at": self.start_at.isoformat(), "end_at": self.end_at.isoformat()}


class LiveBuyOcrReader(Protocol):
    def read_price(
        self,
        target_id: str,
        *,
        preprocessing_mode: str,
        robust_fallback: bool,
    ) -> LivePriceRead | None:
        ...

    def read_order_row(
        self,
        *,
        preprocessing_mode: str,
        robust_fallback: bool,
        use_split_row_fallback: bool,
    ) -> LiveOrderRowRead | None:
        ...


class LiveBuyDigitTemplateMaxPriceReader(Protocol):
    def read_price(
        self,
        *,
        iteration: int,
        phase: str,
        fresh_capture_timestamp: str,
        preprocessing_mode: str,
        robust_fallback: bool,
    ) -> tuple[LivePriceRead | None, DigitTemplateShadowRead]:
        ...


class FixedCoordinateLiveBuyOcrReader:
    """Narrow live-read adapter over the existing fixed-coordinate OCR service."""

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

    def read_price(
        self,
        target_id: str,
        *,
        preprocessing_mode: str,
        robust_fallback: bool,
    ) -> LivePriceRead | None:
        report = self.service.capture_targets(
            (target_id,),
            workflow="buy",
            title_contains=self.title_contains,
            verify_window=True,
            tolerance_px=self.tolerance_px,
            preprocessing_mode=preprocessing_mode,
            robust_ocr=True,
            compare_ocr_configs=robust_fallback,
            max_candidates_per_target=4 if robust_fallback else 1,
        )
        result = report.results[0]
        if not result.success or result.parsed_price is None or result.parsed_price <= 0:
            return None
        values = result.metadata.get("parsed_values", {})
        parsed_type = str(result.metadata.get("parsed_type", "price"))
        preprocessing = result.metadata.get("preprocessing", {})
        return LivePriceRead(
            target_id=target_id,
            raw_text=result.raw_text,
            base_value=result.parsed_price,
            parsed_type=parsed_type,
            b_value=values.get("price_b_value"),
            confidence=result.confidence,
            preprocess_mode=str(preprocessing.get("mode", preprocessing_mode)),
            tesseract_config_id=result.metadata.get("tesseract_config_id"),
            parse_source=str(result.metadata.get("parse_source", "direct")),
            metadata=result.to_dict(),
            crop_frame=result.crop_frame,
        )

    def read_order_row(
        self,
        *,
        preprocessing_mode: str,
        robust_fallback: bool,
        use_split_row_fallback: bool,
    ) -> LiveOrderRowRead | None:
        report = self.service.capture_targets(
            (BUY_ORDER_ROW_TARGET,),
            workflow="buy",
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


class FixedCoordinateDigitTemplateMaxPriceReader:
    """Crop-only fixed-profile reader for digit-template BUY max-price decisions."""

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
        crop = self.service.capture_target_crop(
            BUY_MAX_PRICE_TARGET,
            workflow="buy",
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
class LiveBuyEventRecorder:
    structured_logger: StructuredLogger | None = None
    events: list[LiveBuyEvent] = field(default_factory=list)

    def record(self, event: LiveBuyEvent) -> None:
        self.events.append(event)
        if self.structured_logger is None:
            return
        if event.event_type == "FOREGROUND_POLL":
            level = LogLevel.DEBUG
        elif event.event_type in {"ERROR", "CLICK_BLOCKED", "ARMED_WINDOW_CHANGED", "ARMED_WINDOW_INVALID"}:
            level = LogLevel.ERROR
        elif event.event_type == "PRICE_INPUT_POLL":
            level = LogLevel.DEBUG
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


class GuardedSemanticClickService:
    """Resolves semantic profile targets and delegates every click to ActionExecutor."""

    def __init__(
        self,
        *,
        verifier: BuyStateVerifier,
        action_executor: ActionExecutor,
        recorder: LiveBuyEventRecorder,
        run_id: str,
        mode: LiveBuyMode,
        real_actions: bool,
        clock: Callable[[], datetime],
        monotonic: Callable[[], float],
        guard: BuySubmissionGuard,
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
        state: LiveBuyState,
        iteration: int,
        last_price: int | None = None,
        current_price: int | None = None,
    ) -> ResolvedSemanticClick:
        resolved = self.verifier.resolve_click(target_id)
        self._event(
            "CLICK_REQUESTED",
            target_id,
            resolved,
            state,
            iteration,
            last_price,
            current_price,
            message=f"{'CLICK' if self.real_actions else 'WOULD_CLICK'} {target_id}",
        )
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
            self._event(
                "CLICK_ALLOWED",
                target_id,
                resolved,
                state,
                iteration,
                last_price,
                current_price,
                message="Semantic click passed window, focus, profile, and region prechecks.",
            )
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
            self._event(
                "CLICK_BLOCKED",
                target_id,
                resolved,
                state,
                iteration,
                last_price,
                current_price,
                message=str(exc),
            )
            raise LiveBuyWorkflowError(str(exc)) from exc
        self._event(
            "CLICK_EXECUTED",
            target_id,
            resolved,
            state,
            iteration,
            last_price,
            current_price,
            message=(
                f"Executed one left click for {target_id}."
                if result.dry_run is False
                else f"WOULD_CLICK recorded for {target_id}; no real input was sent."
            ),
        )
        return resolved

    def _event(
        self,
        event_type: str,
        target_id: str,
        resolved: ResolvedSemanticClick,
        state: LiveBuyState,
        iteration: int,
        last_price: int | None,
        current_price: int | None,
        *,
        message: str,
    ) -> None:
        self.recorder.record(
            LiveBuyEvent(
                run_id=self.run_id,
                timestamp=self.clock(),
                monotonic_timestamp=self.monotonic(),
                mode=self.mode.value,
                state=state.value,
                iteration=iteration,
                event_type=event_type,
                target_id=target_id,
                local_point=resolved.local_point,
                local_region=resolved.local_region,
                screen_point=resolved.screen_point,
                screen_region=resolved.screen_region,
                last_max_price=last_price,
                current_max_price=current_price,
                submission_attempted=self.guard.submission_attempted,
                confirmation_click_count=self.guard.confirmation_click_count,
                message=message,
                result="executed" if self.real_actions else "WOULD_CLICK",
                diagnostic_only=not self.real_actions,
                real_action=self.real_actions,
            )
        )


class LiveBuyWorkflow:
    def __init__(
        self,
        *,
        config: LiveBuyConfig,
        verifier: BuyStateVerifier,
        ocr_reader: LiveBuyOcrReader,
        action_executor: ActionExecutor,
        recorder: LiveBuyEventRecorder | None = None,
        clock: Callable[[], datetime] | None = None,
        monotonic: Callable[[], float] | None = None,
        sleeper: Callable[[float], None] | None = None,
        stop_requested: Callable[[], bool] | None = None,
        run_id: str | None = None,
        price_journal: BuyPriceReadJournal | None = None,
        digit_template_shadow: DigitTemplateShadowService | None = None,
        digit_template_decision_reader: LiveBuyDigitTemplateMaxPriceReader | None = None,
    ) -> None:
        self.config = config
        self.verifier = verifier
        self.ocr_reader = ocr_reader
        self.action_executor = action_executor
        self.recorder = recorder or LiveBuyEventRecorder()
        self.clock = clock or (lambda: datetime.now().astimezone())
        self.monotonic = monotonic or time_module.monotonic
        self.sleeper = sleeper or time_module.sleep
        self.stop_requested = stop_requested or (lambda: False)
        self.run_id = run_id or uuid4().hex
        self.workflow_started_at = self.clock()
        self.state = LiveBuyState.WAITING_FOR_START
        self.state_history: list[LiveBuyState] = [self.state]
        self.iteration = 0
        self.last_max_price: LivePriceRead | None = None
        self.current_max_price: LivePriceRead | None = None
        self.price_input: LivePriceRead | None = None
        self.order_row: LiveOrderRowRead | None = None
        self.configured_reset_time: datetime | None = None
        self.monitoring_started_at: datetime | None = None
        self.reset_detected_at: datetime | None = None
        self.reset_detected_monotonic: float | None = None
        self.reset_iteration: int | None = None
        self.price_journal_final_result: str | None = None
        self.reset_window_bounds: _ResetWindowBounds | None = None
        self.reset_window_started = False
        self.reset_window_expired = False
        self.reset_ratio: float | None = None
        self.reset_candidate_valid: bool | None = None
        self.reset_candidate_reject_reason: str | None = None
        self.post_submit_verification_attempted = False
        self.final_verification_result: str | None = None
        self.buy_modal_proven_open = False
        self.timeout_recovery_count = 0
        self.cancel_suppressed_count = 0
        self.blind_cancel_prevented = False
        self.last_timeout_recovery_reason: str | None = None
        self.rejected_reset_recovery_count = 0
        self.adaptive_pacing_current_mode = "fast"
        self.adaptive_pacing_fast_iteration_count = 0
        self.adaptive_pacing_slow_iteration_count = 0
        self.reset_candidate_validated_at: datetime | None = None
        self.max_price_click_intent_at: datetime | None = None
        self.max_price_clicked_at: datetime | None = None
        self.submission_precheck_passed_at: datetime | None = None
        self.submission_intent_recorded_at: datetime | None = None
        self.buy_confirm_clicked_at: datetime | None = None
        self.order_row_read_started_at: datetime | None = None
        self.order_row_parsed_at: datetime | None = None
        self.final_verification_at: datetime | None = None
        self.submit_fast_static_precheck_ready_at: datetime | None = None
        self.submit_fast_times: dict[str, datetime] = {}
        self.submit_fast_monotonic_times: dict[str, float] = {}
        self._submit_fast_defer_noncritical_flush_active = False
        self.price_journal = price_journal
        self.digit_template_shadow = digit_template_shadow
        self.digit_template_decision_reader = digit_template_decision_reader
        self.guard = BuySubmissionGuard(
            armed_run_id=self.run_id,
            submission_allowed=self.config.submit_permission,
        )
        self.reset_selection_guard = ResetPriceSelectionGuard(armed_run_id=self.run_id)
        self.clicks = GuardedSemanticClickService(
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

    def run(self) -> LiveBuyResult:
        try:
            return self._run()
        except KeyboardInterrupt:
            self.action_executor.safety_controller.emergency_stop(
                metadata={"run_id": self.run_id, "source": "Ctrl+C"}
            )
            self._emit("EMERGENCY_STOP", "Ctrl+C requested an emergency stop.")
            return self._finish(
                LiveBuyState.ABORTED_AFTER_SUBMIT if self.guard.submission_attempted else LiveBuyState.STOPPED,
                success=False,
                stop_reason="emergency_stop",
                message="Emergency stop requested; no further clicks are allowed.",
            )
        except LiveBuyWorkflowError as exc:
            state = LiveBuyState.ERROR_AFTER_SUBMIT if self.guard.submission_attempted else LiveBuyState.ABORTED
            self._emit("ABORTED", str(exc), result=state.value)
            return self._finish(state, success=False, stop_reason="safety_abort", message=str(exc))
        except Exception as exc:
            state = LiveBuyState.ERROR_AFTER_SUBMIT if self.guard.submission_attempted else LiveBuyState.ERROR
            self.action_executor.safety_controller.fail(exc, metadata={"run_id": self.run_id})
            self._emit("ERROR", str(exc), result=state.value)
            return self._finish(state, success=False, stop_reason="error", message=str(exc))
        finally:
            self.recorder.flush()

    def _run(self) -> LiveBuyResult:
        self._set_state(LiveBuyState.ARMING)
        self._emit(
            "ARMED",
            "Live BUY run armed with explicit action and submission gates.",
            metadata={
                "config": self.config.to_dict(),
                "selected_success_threshold": self.config.success_quantity_less_than,
            },
        )
        self._emit(
            "MAX_PRICE_OCR_SOURCE_SELECTED",
            f"BUY max-price decision OCR source: {self.config.max_price_ocr_source}.",
            target_id=BUY_MAX_PRICE_TARGET,
            metadata={
                "max_price_ocr_source": self.config.max_price_ocr_source,
                "source_ocr_decision_enabled": self.config.max_price_ocr_source == "engine",
                "digit_template_decision_enabled": self.config.max_price_ocr_source == "digit-template",
            },
        )
        self._emit_digit_template_confidence_threshold_events()
        self._emit_profile_auto_detection_events()
        if self.config.adaptive_pacing.enabled:
            self._emit(
                "ADAPTIVE_PACING_CONFIGURED",
                "Adaptive pacing is enabled for monitoring-loop timings.",
                metadata=self.config.adaptive_pacing.to_dict(),
            )
        self._verify_execute_start_gates()
        if self.config.submit_fast_path.enabled:
            self._emit(
                "SUBMIT_FAST_PATH_ENABLED",
                "Execute submit-fast-path is enabled; existing dynamic guards remain active.",
                metadata=self.config.submit_fast_path.to_dict(),
            )
            if self.config.submit_fast_path.precompute_static_prechecks:
                self._run_submit_fast_static_precheck()
        if (
            self.config.digit_template_shadow_enabled
            and self.digit_template_shadow is not None
            and self.digit_template_shadow.enabled
        ):
            self._emit(
                "DIGIT_TEMPLATE_SHADOW_STARTED",
                "Digit-template OCR shadow mode is enabled for live BUY max-price reads.",
                target_id=BUY_MAX_PRICE_TARGET,
                metadata={
                    "digit_template_shadow": self.digit_template_shadow.config.to_dict(),
                    "log_path": (
                        str(self.digit_template_shadow.actual_log_path)
                        if self.digit_template_shadow.actual_log_path is not None
                        else None
                    ),
                },
            )
        self._wait_for_start_window()
        self._check_stop()

        self._wait_for_game_foreground()
        self._check_stop()

        self._set_state(LiveBuyState.VERIFYING_WINDOW)
        snapshot = self.verifier.verify_window()
        self._emit(
            "WINDOW_VERIFIED",
            "Exactly one foreground FC Online window matches the physical profile.",
            metadata={"window": snapshot.to_dict()},
        )
        if not self.verifier.favorite_page_ready():
            raise LiveBuyWorkflowError("Manual favorite-page start precondition is not confirmed.")
        self._validate_timeout_recovery_anchor_target()
        if self.config.reset_window_enabled:
            stopped = self._wait_for_reset_window_before_first_click()
            if stopped is not None:
                return stopped
            self.verifier.verify_window()
            if not self.verifier.favorite_page_ready():
                raise LiveBuyWorkflowError("Favorite-page start precondition changed while waiting for reset window.")

        self._set_state(LiveBuyState.SELECTING_PLAYER)
        self._click(self.config.row_target_id)
        self._set_state(LiveBuyState.WAITING_FOR_PLAYER_SELECTION)
        row_select_delay_ms = self._effective_delay_ms("after_row_select_ms")
        self._delay_ms(row_select_delay_ms)
        self._emit(
            "PLAYER_SELECTION_SETTLED",
            f"Configured row selection delay completed after {row_select_delay_ms} ms.",
            target_id=self.config.row_target_id,
            metadata={
                "waited_ms": row_select_delay_ms,
                "base_after_row_select_ms": self.config.timing.after_row_select_ms,
                "selection_verification": "delay_settled",
            },
        )

        self._set_state(LiveBuyState.OPENING_INITIAL_BUY_WINDOW)
        self.buy_modal_proven_open = False
        self._click("favorite.buy_open_button")
        baseline = self._wait_for_buy_window_price(iteration=0, phase="baseline")

        self._set_state(LiveBuyState.READING_BASELINE_PRICE)
        self.last_max_price = baseline
        self._emit_price("BASELINE_PRICE_CAPTURED", self.last_max_price, "Baseline max price captured.")
        self._record_baseline_price(self.last_max_price)

        self._set_state(LiveBuyState.CLOSING_INITIAL_BUY_WINDOW)
        self._click("buy.cancel_button")
        self.buy_modal_proven_open = False
        if self.config.mode == LiveBuyMode.CLICK_SMOKE_TEST:
            self._delay_ms(self._effective_delay_ms("after_cancel_click_ms"))
            return self._finish(
                LiveBuyState.STOPPED,
                success=True,
                stop_reason="click_smoke_test_complete",
                message="Click smoke test completed without selecting or confirming a BUY order.",
            )
        self._handle_cancel_reopen_wait(reason="initial_cancel")

        if self.config.mode in {LiveBuyMode.MONITOR_TEST, LiveBuyMode.RESET_PRICE_TEST}:
            return self._run_monitor_test()

        return self._run_execute_monitoring()

    def _verify_execute_start_gates(self) -> None:
        if self.config.mode != LiveBuyMode.EXECUTE:
            return
        if not self.config.trusted_max_price_click_token:
            self._emit(
                "TRUSTED_MAX_PRICE_CLICK_TOKEN_MISSING",
                "Execute requires the trusted max-price-click token before any submit-capable action.",
                result="missing",
                metadata={"expected_token": TRUSTED_MAX_PRICE_CLICK_TOKEN},
            )
            raise LiveBuyWorkflowError("--trusted-max-price-click-token is required for execute mode.")
        if not self.config.trusted_max_price_click_token_valid:
            self._emit(
                "TRUSTED_MAX_PRICE_CLICK_TOKEN_INVALID",
                "Execute trusted max-price-click token is invalid.",
                result="invalid",
            )
            raise LiveBuyWorkflowError("--trusted-max-price-click-token is invalid for execute mode.")
        self._emit(
            "TRUSTED_MAX_PRICE_CLICK_TOKEN_VERIFIED",
            "Execute trusted max-price-click token is verified for one reset-price selection.",
            result="verified",
        )
        if self.config.reset_ratio_min is None or self.config.reset_ratio_max is None:
            raise LiveBuyWorkflowError("--reset-ratio-min and --reset-ratio-max are required for execute mode.")

    def _emit_profile_auto_detection_events(self) -> None:
        metadata = self.config.profile_auto_detection
        selected_context = self.config.selected_profile_context
        if selected_context:
            self._emit(
                "PROFILE_GEOMETRY_APPROVED",
                "Fixed profile geometry is approved for the selected live BUY mode.",
                result="approved",
                metadata={
                    **deepcopy(selected_context),
                    "mode": self.config.mode.value,
                    "diagnostic_allowed": bool(selected_context.get("allow_unvalidated_profile_diagnostic")),
                },
            )
            if selected_context.get("selected_from_registry"):
                self._emit(
                    "PROFILE_GEOMETRY_APPROVED_BY_REGISTRY",
                    "Fixed profile geometry was approved by the profile registry.",
                    result="approved_by_registry",
                    metadata={
                        **deepcopy(selected_context),
                        "mode": self.config.mode.value,
                    },
                )
        if not metadata:
            return
        selected = metadata.get("selected_profile") if isinstance(metadata.get("selected_profile"), dict) else {}
        fixed_profile = selected.get("fixed_profile") if isinstance(selected, dict) else None
        digit_template_dir = selected.get("digit_template_dir") if isinstance(selected, dict) else None
        status = selected.get("status") if isinstance(selected, dict) else None
        self._emit(
            "PROFILE_AUTO_DETECTED",
            "Fixed profile was auto-detected from registered physical client geometry.",
            metadata=metadata,
        )
        match_mode = str(metadata.get("profile_match_mode") or "exact")
        if match_mode == "tolerance":
            self._emit(
                "PROFILE_AUTO_MATCH_TOLERANCE",
                "Fixed profile was selected by physical client-size tolerance; no runtime scaling is applied.",
                result="tolerance",
                metadata={
                    "measured": (
                        f"{metadata.get('measured_physical_client_width')}x"
                        f"{metadata.get('measured_physical_client_height')}"
                    ),
                    "canonical": (
                        f"{metadata.get('canonical_physical_client_width')}x"
                        f"{metadata.get('canonical_physical_client_height')}"
                    ),
                    "delta_width": metadata.get("measured_delta_width"),
                    "delta_height": metadata.get("measured_delta_height"),
                    "tolerance_px": metadata.get("profile_match_tolerance_px"),
                    "selected_profile_id": selected.get("profile_id"),
                    "selected_profile_status": selected.get("status"),
                    "profile_match_warning": metadata.get("profile_match_warning"),
                },
            )
        elif match_mode == "exact":
            self._emit(
                "PROFILE_AUTO_MATCH_EXACT",
                "Fixed profile was selected by exact physical client-size match.",
                result="exact",
                metadata={
                    "measured": (
                        f"{metadata.get('measured_physical_client_width')}x"
                        f"{metadata.get('measured_physical_client_height')}"
                    ),
                    "canonical": (
                        f"{metadata.get('canonical_physical_client_width')}x"
                        f"{metadata.get('canonical_physical_client_height')}"
                    ),
                    "selected_profile_id": selected.get("profile_id"),
                    "selected_profile_status": selected.get("status"),
                    "tolerance_px": metadata.get("profile_match_tolerance_px"),
                },
            )
        if fixed_profile:
            self._emit(
                "PROFILE_AUTO_SELECTED_FIXED_PROFILE",
                f"Auto-selected fixed profile: {fixed_profile}.",
                metadata={"fixed_profile": fixed_profile, "profile_id": selected.get("profile_id")},
            )
        if digit_template_dir:
            self._emit(
                "PROFILE_AUTO_SELECTED_DIGIT_TEMPLATE_DIR",
                f"Auto-selected digit-template directory: {digit_template_dir}.",
                metadata={"digit_template_dir": digit_template_dir, "profile_id": selected.get("profile_id")},
            )
        if status:
            self._emit(
                "PROFILE_AUTO_STATUS",
                f"Auto-selected profile status: {status}.",
                result=str(status),
                metadata={"status": status, "profile_id": selected.get("profile_id")},
            )
            if metadata.get("unvalidated_diagnostic_allowed"):
                self._emit(
                    "PROFILE_UNVALIDATED_DIAGNOSTIC_ALLOWED",
                    "Unvalidated fixed profile is allowed for monitor-test diagnostics only; submission remains blocked.",
                    result="diagnostic_allowed",
                    metadata={"status": status, "profile_id": selected.get("profile_id")},
                )

    def _emit_digit_template_confidence_threshold_events(self) -> None:
        threshold = self.config.digit_template_confidence_threshold_for(BUY_MAX_PRICE_TARGET)
        if threshold is None:
            return
        selected_context = self.config.selected_profile_context
        width = selected_context.get("physical_client_width")
        height = selected_context.get("physical_client_height")
        source = self.config.digit_template_confidence_threshold_source_for(BUY_MAX_PRICE_TARGET) or "unknown"
        metadata = {
            "target_id": BUY_MAX_PRICE_TARGET,
            "profile_id": selected_context.get("profile_id"),
            "client_size": f"{width}x{height}" if isinstance(width, int) and isinstance(height, int) else None,
            "physical_client_width": width,
            "physical_client_height": height,
            "threshold": threshold,
            "source": source,
            "selected_profile_context": deepcopy(selected_context),
        }
        self._emit(
            "DIGIT_TEMPLATE_CONFIDENCE_THRESHOLD_SELECTED",
            f"Digit-template confidence threshold for {BUY_MAX_PRICE_TARGET}: {threshold:.2f}.",
            target_id=BUY_MAX_PRICE_TARGET,
            metadata=metadata,
        )
        if source == "override":
            self._emit(
                "DIGIT_TEMPLATE_CONFIDENCE_THRESHOLD_OVERRIDE_USED",
                "Digit-template confidence threshold override is active for diagnostics.",
                target_id=BUY_MAX_PRICE_TARGET,
                metadata=metadata,
            )

    def _run_execute_monitoring(self) -> LiveBuyResult:
        self._set_state(LiveBuyState.MONITORING_RESET)
        self.monitoring_started_at = self.clock()
        monitoring_started_monotonic = self.monotonic()
        self._emit(
            "MONITORING_STARTED",
            "Execute BUY reset monitoring started; submission remains blocked until a valid reset candidate passes all gates.",
            metadata={"submit_permission": self.config.submit_permission},
        )
        while True:
            self._check_stop()
            elapsed_monitor_ms = int((self.monotonic() - monitoring_started_monotonic) * 1000)
            stopped = self._check_monitoring_limits(elapsed_monitor_ms, execute_mode=True)
            if stopped is not None:
                return stopped
            self.iteration += 1
            self._select_adaptive_pacing_for_iteration()
            self._emit(
                "MONITOR_ITERATION_STARTED",
                f"Execute BUY monitoring iteration {self.iteration} started.",
                metadata={"elapsed_monitor_ms": elapsed_monitor_ms},
            )
            self.verifier.verify_window()
            if self.config.favorite_page_ready_policy == "verify" and not self.verifier.favorite_page_ready():
                raise LiveBuyWorkflowError("Favorite page state is ambiguous before opening BUY.")
            self._set_state(LiveBuyState.OPENING_BUY_WINDOW)
            self.buy_modal_proven_open = False
            self._click("favorite.buy_open_button")
            current = self._wait_for_buy_window_price(
                iteration=self.iteration,
                phase="current",
                raise_on_timeout=False,
            )
            if current is None:
                recovered = self._handle_pre_submit_buy_window_timeout(
                    reason="execute_unreadable_current_price",
                )
                if recovered:
                    self._delay_ms(self._effective_delay_ms("loop_delay_ms"))
                    self._set_state(LiveBuyState.MONITORING_RESET)
                    continue
                return self._finish(
                    LiveBuyState.ABORTED,
                    success=False,
                    stop_reason="buy_window_open_timeout",
                    message="BUY window max-price readiness timed out before submit; cancel was suppressed because the BUY modal was not proven open.",
                )
            self._set_state(LiveBuyState.READING_CURRENT_PRICE)
            self.current_max_price = current
            self._emit_price("CURRENT_PRICE_CAPTURED", current, "Current max price captured.")
            self._set_state(LiveBuyState.COMPARING_PRICE)
            comparison = "NO_RESET" if current.base_value == self.last_max_price.base_value else "RESET_DETECTED"
            self._emit(
                "PRICE_COMPARED",
                f"Compared CurrentMaxPrice with LastMaxPrice: {comparison}.",
                result=comparison,
                metadata={
                    "LastMaxPrice": self.last_max_price.to_dict(),
                    "CurrentMaxPrice": current.to_dict(),
                    "elapsed_monitor_ms": elapsed_monitor_ms,
                },
            )
            self._record_current_price(
                current,
                comparison_result=comparison,
                elapsed_monitor_ms=elapsed_monitor_ms,
            )
            if comparison == "NO_RESET":
                self._set_state(LiveBuyState.NO_RESET)
                self._emit_price("NO_RESET", current, "Max price is unchanged.")
                self._set_state(LiveBuyState.CLOSING_BUY_WINDOW)
                self._click_cancel_when_modal_proven(reason="execute_no_reset_cancel")
                self._handle_cancel_reopen_wait(reason="execute_no_reset_cancel")
                self._delay_ms(self._effective_delay_ms("loop_delay_ms"))
                self._set_state(LiveBuyState.MONITORING_RESET)
                continue
            validation = self._validate_reset_candidate(current)
            if not validation["valid"]:
                self._set_state(LiveBuyState.RESET_CANDIDATE_REJECTED)
                self._emit(
                    "RESET_CANDIDATE_REJECTED",
                    "Changed max price was rejected by execute reset-candidate validation.",
                    target_id=BUY_MAX_PRICE_TARGET,
                    raw_ocr_text=current.raw_text,
                    parsed_price=current.base_value,
                    result="rejected",
                    metadata=validation,
                )
                self._set_state(LiveBuyState.CLOSING_BUY_WINDOW)
                self._click_cancel_when_modal_proven(reason="reset_candidate_rejected")
                self._handle_cancel_reopen_wait(reason="reset_candidate_rejected")
                if self.config.timeout_recovery.row_reload_on_reset_candidate_rejected:
                    self._handle_rejected_reset_row_reload()
                self._delay_ms(self._effective_delay_ms("loop_delay_ms"))
                self._set_state(LiveBuyState.MONITORING_RESET)
                continue
            self._set_state(LiveBuyState.RESET_DETECTED)
            self.reset_detected_at = self.clock()
            self.reset_detected_monotonic = self.monotonic()
            self.reset_iteration = self.iteration
            self._emit_price(
                "RESET_DETECTED",
                current,
                "A changed positive max price was detected.",
                metadata={
                    "LastMaxPrice": self.last_max_price.to_dict(),
                    "CurrentMaxPrice": current.to_dict(),
                    "reset_time": self.reset_detected_at.isoformat(),
                    "iteration": self.iteration,
                    "reset_candidate": validation,
                },
            )
            self._record_reset_timing_started(validation)
            self.reset_candidate_validated_at = self.clock()
            self._emit(
                "RESET_CANDIDATE_VALIDATED",
                "Execute reset candidate passed ratio, parse, confidence, and freshness validation.",
                target_id=BUY_MAX_PRICE_TARGET,
                raw_ocr_text=current.raw_text,
                parsed_price=current.base_value,
                result="validated",
                metadata=validation,
            )
            self._record_reset_candidate_timing()
            return self._run_execute_after_detection()

    def _check_monitoring_limits(self, elapsed_monitor_ms: int, *, execute_mode: bool) -> LiveBuyResult | None:
        label = "Execute" if execute_mode else "Monitor-test"
        if self._reset_window_has_expired():
            self.reset_window_expired = True
            self._emit(
                "RESET_WINDOW_EXPIRED",
                "Reset window expired before the next monitoring iteration.",
                result="expired",
                metadata=self._reset_window_metadata(),
            )
            self._emit(
                "RESET_WINDOW_STOPPED",
                "Monitoring stopped because the configured reset window expired.",
                result="expired",
                metadata=self._reset_window_metadata(),
            )
            return self._finish(
                LiveBuyState.STOPPED,
                success=True,
                stop_reason="reset_window_expired",
                message="Reset window expired before reset detection; no submit action was attempted.",
            )
        if self.config.timing.max_iterations > 0 and self.iteration >= self.config.timing.max_iterations:
            self._emit("MAX_ITERATIONS_REACHED", f"{label} reached the configured iteration limit.")
            return self._finish(
                LiveBuyState.STOPPED,
                success=not execute_mode,
                stop_reason="max_iterations",
                message=f"{label} stopped at the configured iteration limit before submission.",
            )
        if (
            self.config.timing.max_monitor_seconds > 0
            and elapsed_monitor_ms >= self.config.timing.max_monitor_seconds * 1000
        ):
            self._set_terminal_nonfinish_state(LiveBuyState.MONITOR_TIMEOUT)
            self._emit("MONITOR_TIMEOUT", f"{label} reached the configured time limit.")
            return self._finish(
                LiveBuyState.STOPPED,
                success=not execute_mode,
                stop_reason="max_monitor_timeout",
                message=f"{label} stopped at the configured time limit before submission.",
            )
        return None

    def _validate_reset_candidate(self, current: LivePriceRead) -> dict[str, Any]:
        if self.last_max_price is None:
            raise LiveBuyWorkflowError("Reset candidate validation requires LastMaxPrice.")
        ratio = current.base_value / self.last_max_price.base_value
        self.reset_ratio = ratio
        min_ratio = self.config.reset_ratio_min
        max_ratio = self.config.reset_ratio_max
        reason: str | None = None
        valid = True
        if current.base_value <= 0:
            valid = False
            reason = "non_positive_current_price"
        elif current.base_value == self.last_max_price.base_value:
            valid = False
            reason = "unchanged_price"
        elif min_ratio is None or max_ratio is None:
            valid = False
            reason = "missing_ratio_bounds"
        elif ratio < min_ratio or ratio > max_ratio:
            valid = False
            reason = "ratio_out_of_bounds"
        self.reset_candidate_valid = valid
        self.reset_candidate_reject_reason = reason
        return {
            "valid": valid,
            "reject_reason": reason,
            "reset_ratio": ratio,
            "reset_ratio_min": min_ratio,
            "reset_ratio_max": max_ratio,
            "LastMaxPrice": self.last_max_price.to_dict(),
            "CurrentMaxPrice": current.to_dict(),
            "max_price_ocr_source": self.config.max_price_ocr_source,
            "digit_template_confidence": current.metadata.get("digit_template_confidence", current.confidence),
            "confidence_ok": True,
        }

    def _run_submit_fast_static_precheck(self) -> None:
        self._mark_submit_fast_timing(
            "static_precheck_started",
            "SUBMIT_FAST_STATIC_PRECHECK_STARTED",
            "Submit-fast-path static prechecks started before monitoring.",
            metadata=self.config.submit_fast_path.to_dict(),
        )
        self._validate_submission_static_preconditions()
        self.submit_fast_static_precheck_ready_at = self.clock()
        self._set_submit_fast_time("static_precheck_ready", timestamp=self.submit_fast_static_precheck_ready_at)
        self._emit(
            "SUBMIT_FAST_STATIC_PRECHECK_READY",
            "Submit-fast-path static prechecks are ready; dynamic guards will still run before confirm.",
            result="ready",
            metadata={
                "submit_fast_path": self.config.submit_fast_path.to_dict(),
                "profile_id": self.verifier.profile.profile_id,
                "max_price_click_target_ready": True,
                "confirm_button_target_ready": True,
                "submission_guard": self.guard.to_dict(),
                "reset_price_selection_guard": self.reset_selection_guard.to_dict(),
            },
        )

    def _validate_submission_static_preconditions(self) -> None:
        if self.config.mode != LiveBuyMode.EXECUTE:
            raise LiveBuyWorkflowError("BUY confirmation is allowed only in execute mode.")
        if not self.config.enable_real_actions:
            raise LiveBuyWorkflowError("BUY confirmation requires real actions to be enabled.")
        if not self.config.allow_submit_buy:
            raise LiveBuyWorkflowError("BUY confirmation requires --allow-submit-buy.")
        if self.config.confirm_submit_token != CONFIRM_SUBMIT_TOKEN:
            raise LiveBuyWorkflowError("BUY confirmation requires --confirm-submit-token CONFIRM_SINGLE_BUY.")
        if not self.config.submit_permission:
            raise LiveBuyWorkflowError(
                "BUY confirmation is blocked: enable real actions, allow-submit-buy, exact token, and ARM SINGLE BUY are all required."
            )
        if not self.config.trusted_max_price_click_permission:
            raise LiveBuyWorkflowError("BUY confirmation is blocked: trusted max-price-click token was not verified.")
        if self.config.reset_ratio_min is None or self.config.reset_ratio_max is None:
            raise LiveBuyWorkflowError("BUY confirmation requires explicit reset ratio bounds.")
        self.verifier.profile.validate_fixed_client_profile(
            expected_width=self.config.approved_profile_width or self.verifier.profile.reference_client_width,
            expected_height=self.config.approved_profile_height or self.verifier.profile.reference_client_height,
        )
        self.verifier.profile.validate_coordinate_mode(self.config.coordinate_mode)
        findings = {
            (item.category, item.target_id): item
            for item in self.verifier.profile.validate_profile().findings
        }
        for target_id in ("buy.max_price_click", "buy.confirm_button"):
            if target_id not in self.verifier.profile.click_targets:
                raise LiveBuyWorkflowError(f"Required submit target {target_id!r} is missing from the fixed profile.")
            finding = findings.get(("click_target", target_id))
            if finding is None or not finding.valid or finding.status != "ready":
                raise LiveBuyWorkflowError(f"Required submit target {target_id!r} is not READY.")
        if self.guard.submission_attempted or self.guard.confirmation_click_count != 0:
            raise LiveBuyWorkflowError("Initial single-submit invariant is not clean.")

    def _run_execute_after_detection(self) -> LiveBuyResult:
        if self.current_max_price is None:
            raise LiveBuyWorkflowError("Execute requires a valid CurrentMaxPrice.")
        if self.config.submit_fast_path.enabled:
            return self._run_execute_submit_fast_after_detection()
        self._select_reset_max_price(
            mode_label="execute",
            clicked_message="Clicked buy.max_price_click exactly once; submission precheck is next.",
        )
        self._run_submission_precheck()
        self._submit_buy_once()
        return self._verify_post_submit_order()

    def _run_execute_submit_fast_after_detection(self) -> LiveBuyResult:
        if self.current_max_price is None:
            raise LiveBuyWorkflowError("Execute submit-fast-path requires a valid CurrentMaxPrice.")
        self._mark_submit_fast_timing(
            "path_started",
            "SUBMIT_FAST_PATH_STARTED",
            "Submit-fast-path started after validated reset detection.",
            metadata=self.config.submit_fast_path.to_dict(),
        )
        self._mark_submit_fast_timing(
            "max_price_click_requested",
            "SUBMIT_FAST_MAX_PRICE_CLICK_REQUESTED",
            "Submit-fast-path is requesting the one permitted max-price click.",
            target_id="buy.max_price_click",
        )
        self._begin_submit_fast_noncritical_flush_deferral()
        self._select_reset_max_price(
            mode_label="execute",
            clicked_message="Clicked buy.max_price_click exactly once; fast submission precheck is next.",
            delay_after_click=False,
        )
        self._mark_submit_fast_timing(
            "max_price_click_executed",
            "SUBMIT_FAST_MAX_PRICE_CLICK_EXECUTED",
            "Submit-fast-path completed the one permitted max-price click.",
            target_id="buy.max_price_click",
        )
        delay_ms = self._submit_fast_after_max_price_click_delay_ms()
        self._mark_submit_fast_timing(
            "after_max_price_wait_started",
            "SUBMIT_FAST_AFTER_MAX_PRICE_WAIT_STARTED",
            f"Submit-fast-path waiting {delay_ms}ms after max-price click.",
            metadata={
                "delay_ms": delay_ms,
                "force_fast_timing": self.config.submit_fast_path.force_fast_timing,
                "adaptive_pacing_mode": self.adaptive_pacing_current_mode,
            },
        )
        self._delay_ms(delay_ms)
        self._mark_submit_fast_timing(
            "after_max_price_wait_completed",
            "SUBMIT_FAST_AFTER_MAX_PRICE_WAIT_COMPLETED",
            "Submit-fast-path post max-price-click wait completed.",
            metadata={"delay_ms": delay_ms},
        )
        self._run_submission_precheck(submit_fast=True)
        self._submit_buy_once(submit_fast=True)
        return self._verify_post_submit_order()

    def _run_monitor_test(self) -> LiveBuyResult:
        self._set_state(LiveBuyState.MONITORING_RESET)
        self.monitoring_started_at = self.clock()
        monitoring_started_monotonic = self.monotonic()
        self._emit(
            "MONITORING_STARTED",
            "Monitor-test started; BUY submission remains blocked.",
            metadata={"submit_permission": self.config.submit_permission},
        )
        while True:
            self._check_stop()
            elapsed_monitor_ms = int((self.monotonic() - monitoring_started_monotonic) * 1000)
            if self._reset_window_has_expired():
                self.reset_window_expired = True
                self._emit(
                    "RESET_WINDOW_EXPIRED",
                    "Reset window expired before the next monitoring iteration.",
                    result="expired",
                    metadata=self._reset_window_metadata(),
                )
                self._emit(
                    "RESET_WINDOW_STOPPED",
                    "Monitoring stopped because the configured reset window expired.",
                    result="expired",
                    metadata=self._reset_window_metadata(),
                )
                return self._finish(
                    LiveBuyState.STOPPED,
                    success=True,
                    stop_reason="reset_window_expired",
                    message="Reset window expired before reset detection; no submit action was attempted.",
                )
            if self.config.timing.max_iterations > 0 and self.iteration >= self.config.timing.max_iterations:
                self._emit("MAX_ITERATIONS_REACHED", "Monitor-test reached the configured iteration limit.")
                return self._finish(
                    LiveBuyState.STOPPED,
                    success=True,
                    stop_reason="max_iterations",
                    message="Monitor-test stopped at the configured iteration limit without submission.",
                )
            if (
                self.config.timing.max_monitor_seconds > 0
                and elapsed_monitor_ms >= self.config.timing.max_monitor_seconds * 1000
            ):
                self._set_terminal_nonfinish_state(LiveBuyState.MONITOR_TIMEOUT)
                self._emit("MONITOR_TIMEOUT", "Monitor-test reached the configured time limit.")
                return self._finish(
                    LiveBuyState.STOPPED,
                    success=True,
                    stop_reason="max_monitor_timeout",
                    message="Monitor-test stopped at the configured time limit without submission.",
                )
            self.iteration += 1
            self._select_adaptive_pacing_for_iteration()
            self._emit(
                "MONITOR_ITERATION_STARTED",
                f"Monitor-test iteration {self.iteration} started.",
                metadata={"elapsed_monitor_ms": elapsed_monitor_ms},
            )
            self.verifier.verify_window()
            if self.config.favorite_page_ready_policy == "verify" and not self.verifier.favorite_page_ready():
                raise LiveBuyWorkflowError("Favorite page state is ambiguous before opening BUY.")
            self._set_state(LiveBuyState.OPENING_BUY_WINDOW)
            self.buy_modal_proven_open = False
            self._click("favorite.buy_open_button")
            current = self._wait_for_buy_window_price(
                iteration=self.iteration,
                phase="current",
                raise_on_timeout=False,
            )
            if current is None:
                recovered = self._handle_pre_submit_buy_window_timeout(reason="unreadable_current_price")
                if recovered:
                    self._delay_ms(self._effective_delay_ms("loop_delay_ms"))
                    self._set_state(LiveBuyState.MONITORING_RESET)
                    continue
                return self._finish(
                    LiveBuyState.ABORTED,
                    success=False,
                    stop_reason="buy_window_open_timeout",
                    message="BUY window max-price readiness timed out; cancel was suppressed because the BUY modal was not proven open.",
                )
            self._set_state(LiveBuyState.READING_CURRENT_PRICE)
            self.current_max_price = current
            self._emit_price("CURRENT_PRICE_CAPTURED", current, "Current max price captured.")
            self._set_state(LiveBuyState.COMPARING_PRICE)
            comparison = (
                "NO_RESET" if current.base_value == self.last_max_price.base_value else "RESET_DETECTED"
            )
            self._emit(
                "PRICE_COMPARED",
                f"Compared CurrentMaxPrice with LastMaxPrice: {comparison}.",
                result=comparison,
                metadata={
                    "LastMaxPrice": self.last_max_price.to_dict(),
                    "CurrentMaxPrice": current.to_dict(),
                    "elapsed_monitor_ms": int((self.monotonic() - monitoring_started_monotonic) * 1000),
                },
            )
            self._record_current_price(
                current,
                comparison_result=comparison,
                elapsed_monitor_ms=int((self.monotonic() - monitoring_started_monotonic) * 1000),
            )
            if comparison == "RESET_DETECTED":
                self._set_state(LiveBuyState.RESET_DETECTED)
                self.reset_detected_at = self.clock()
                self.reset_detected_monotonic = self.monotonic()
                self.reset_iteration = self.iteration
                self._emit_price(
                    "RESET_DETECTED",
                    current,
                    "A changed positive max price was detected; monitor-test stops before selection or submission.",
                    metadata={
                        "LastMaxPrice": self.last_max_price.to_dict(),
                        "CurrentMaxPrice": current.to_dict(),
                        "elapsed_monitor_ms": int((self.monotonic() - monitoring_started_monotonic) * 1000),
                    },
                )
                if self.config.mode == LiveBuyMode.RESET_PRICE_TEST:
                    return self._run_reset_price_test_after_detection()
                self._set_state(LiveBuyState.MONITOR_TEST_COMPLETED)
                self._emit(
                    "MONITOR_TEST_COMPLETED",
                    "Reset detected. Monitor-test stopped before selecting or submitting a BUY order. Return to the favorite page manually before another run.",
                    result="RESET_DETECTED",
                )
                return self._finish(
                    LiveBuyState.STOPPED,
                    success=True,
                    stop_reason="reset_detected_monitor_test",
                    message=(
                        "Reset detected. Monitor-test stopped before selecting or submitting a BUY order. "
                        "Return to the favorite page manually before another run."
                    ),
                )

            self._set_state(LiveBuyState.NO_RESET)
            self._emit_price("NO_RESET", current, f"{current.raw_text} == {self.last_max_price.raw_text}.")
            self._set_state(LiveBuyState.CLOSING_BUY_WINDOW)
            self._click_cancel_when_modal_proven(reason="no_reset_cancel")
            self._handle_cancel_reopen_wait(reason="no_reset_cancel")
            self._delay_ms(self._effective_delay_ms("loop_delay_ms"))
            self._set_state(LiveBuyState.MONITORING_RESET)

    def _run_reset_price_test_after_detection(self) -> LiveBuyResult:
        if self.current_max_price is None:
            raise LiveBuyWorkflowError("Reset-price test requires a valid CurrentMaxPrice.")
        self._select_reset_max_price(
            mode_label="reset-price-test",
            clicked_message="Clicked buy.max_price_click exactly once; no confirm click is allowed in reset-price-test.",
        )
        self.price_journal_final_result = "RESET_PRICE_SELECTION_COMPLETED"
        self._emit(
            "RESET_PRICE_SELECTION_COMPLETED",
            "Reset max price was selected exactly once; reset-price-test stops before price-input verification or confirmation.",
            target_id="buy.max_price_click",
            parsed_price=self.current_max_price.base_value,
            result="selected_once",
            metadata={
                "reset_price_selection_guard": self.reset_selection_guard.to_dict(),
                "submission_guard": self.guard.to_dict(),
                "price_input_verification_skipped": True,
            },
        )
        self._set_state(LiveBuyState.RESET_PRICE_TEST_COMPLETED)
        self._emit(
            "RESET_PRICE_TEST_COMPLETED",
            "Reset price selected once. No price input OCR and no BUY confirmation were attempted.",
            result="RESET_PRICE_SELECTION_COMPLETED",
            metadata={
                "reset_price_selection_guard": self.reset_selection_guard.to_dict(),
                "submission_guard": self.guard.to_dict(),
                "price_input_verification_skipped": True,
            },
        )
        return self._finish(
            LiveBuyState.STOPPED,
            success=True,
            stop_reason="reset_price_selection_complete",
            message="Reset price selected exactly once. Reset-price-test stopped before price-input verification or BUY confirmation.",
        )

    def _select_reset_max_price(self, *, mode_label: str, clicked_message: str, delay_after_click: bool = True) -> None:
        if self.current_max_price is None:
            raise LiveBuyWorkflowError("A valid CurrentMaxPrice is required before reset-price selection.")
        if self.config.mode == LiveBuyMode.EXECUTE and not self.config.trusted_max_price_click_permission:
            raise LiveBuyWorkflowError("Trusted max-price-click gate is not satisfied for execute mode.")
        self._set_state(LiveBuyState.SELECTING_NEW_MAX_PRICE)
        self.reset_selection_guard.prepare_selection(
            target_id="buy.max_price_click",
            price_base_value=self.current_max_price.base_value,
        )
        self._emit(
            "RESET_PRICE_SELECTION_GUARD_PASSED",
            f"Reset-price selection guard permits exactly one buy.max_price_click for {mode_label}.",
            target_id="buy.max_price_click",
            parsed_price=self.current_max_price.base_value,
            result="guard_passed",
            metadata={
                "reset_price_selection_guard": self.reset_selection_guard.to_dict(),
                "trusted_max_price_click_permission": self.config.trusted_max_price_click_permission,
            },
        )
        self._emit(
            "RESET_PRICE_CLICK_INTENT_RECORDED",
            "Reset-price selection intent recorded; one max-price click is permitted.",
            target_id="buy.max_price_click",
            parsed_price=self.current_max_price.base_value,
            result="intent_persisted",
            metadata={"reset_price_selection_guard": self.reset_selection_guard.to_dict()},
        )
        self.max_price_click_intent_at = self.clock()
        self._record_reset_price_click_intent(self.current_max_price)
        self._emit_price(
            "RESET_PRICE_CLICK_REQUESTED",
            self.current_max_price,
            "Requesting exactly one semantic click on buy.max_price_click.",
            metadata={"reset_price_selection_guard": self.reset_selection_guard.to_dict()},
        )
        self._click("buy.max_price_click")
        self.reset_selection_guard.record_selection_clicked(self.clock())
        self.max_price_clicked_at = self.clock()
        self._emit_price(
            "RESET_PRICE_CLICKED",
            self.current_max_price,
            clicked_message,
            metadata={"reset_price_selection_guard": self.reset_selection_guard.to_dict()},
        )
        self._record_reset_price_clicked(self.current_max_price)
        self._record_reset_price_click_timing()
        if delay_after_click:
            self._delay_ms(self._effective_delay_ms("after_max_price_click_ms"))

    def _run_submission_precheck(self, *, submit_fast: bool = False) -> None:
        if submit_fast:
            self._mark_submit_fast_timing(
                "dynamic_precheck_started",
                "SUBMIT_FAST_DYNAMIC_PRECHECK_STARTED",
                "Submit-fast-path dynamic pre-confirm checks started.",
                target_id="buy.confirm_button",
            )
        self._validate_submission_static_preconditions()
        if self.current_max_price is None:
            raise LiveBuyWorkflowError("Submission precheck requires a valid CurrentMaxPrice.")
        if self.guard.submission_attempted or self.guard.confirmation_click_count != 0:
            raise LiveBuyWorkflowError("BUY confirmation has already been attempted.")
        if self.reset_selection_guard.selection_click_count != 1:
            raise LiveBuyWorkflowError("BUY confirmation requires exactly one prior max-price selection click.")
        if self.current_max_price.base_value <= 0:
            raise LiveBuyWorkflowError("BUY confirmation requires a positive CurrentMaxPrice.")
        if not self.buy_modal_proven_open:
            raise LiveBuyWorkflowError("BUY confirmation requires a proven-open BUY modal.")
        self.verifier.verify_window()
        if submit_fast and self.config.submit_fast_path.skip_confirm_button_ready:
            self._record_submit_fast_confirm_button_ready_skip()
        elif submit_fast:
            self._mark_submit_fast_timing(
                "confirm_button_ready_started",
                "SUBMIT_FAST_CONFIRM_BUTTON_READY_STARTED",
                "Submit-fast-path confirm-button readiness check started.",
                target_id="buy.confirm_button",
            )
            if not self.verifier.confirm_button_ready():
                raise LiveBuyWorkflowError("BUY confirm button state could not be established in its fixed ROI.")
            self._mark_submit_fast_timing(
                "confirm_button_ready_passed",
                "SUBMIT_FAST_CONFIRM_BUTTON_READY_PASSED",
                "Submit-fast-path confirm-button readiness check passed.",
                target_id="buy.confirm_button",
            )
        else:
            if not self.verifier.confirm_button_ready():
                raise LiveBuyWorkflowError("BUY confirm button state could not be established in its fixed ROI.")
        if submit_fast:
            self._mark_submit_fast_timing(
                "confirm_resolve_started",
                "SUBMIT_FAST_CONFIRM_RESOLVE_STARTED",
                "Submit-fast-path semantic confirm target resolve started.",
                target_id="buy.confirm_button",
            )
        self.verifier.resolve_click("buy.confirm_button")
        if submit_fast:
            self._mark_submit_fast_timing(
                "confirm_resolve_completed",
                "SUBMIT_FAST_CONFIRM_RESOLVE_COMPLETED",
                "Submit-fast-path semantic confirm target resolve completed.",
                target_id="buy.confirm_button",
            )
        self.submission_precheck_passed_at = self.clock()
        self._emit(
            "SUBMISSION_PRECHECK_PASSED",
            "Execute submit precheck passed after reset-price selection.",
            target_id="buy.confirm_button",
            parsed_price=self.current_max_price.base_value,
            result="passed",
            metadata={
                "submission_guard": self.guard.to_dict(),
                "reset_price_selection_guard": self.reset_selection_guard.to_dict(),
                "submit_permission": self.config.submit_permission,
                "trusted_max_price_click_permission": self.config.trusted_max_price_click_permission,
                "price_input_verification_skipped": True,
            },
        )
        if submit_fast:
            self._emit(
                "SUBMIT_FAST_DYNAMIC_PRECHECK_PASSED",
                "Submit-fast-path dynamic pre-confirm checks passed.",
                target_id="buy.confirm_button",
                parsed_price=self.current_max_price.base_value,
                result="passed",
                metadata=self._submit_fast_timing_metadata(),
            )

    def _submit_buy_once(self, *, submit_fast: bool = False) -> None:
        if self.current_max_price is None:
            raise LiveBuyWorkflowError("Submission requires a valid CurrentMaxPrice.")
        self._set_state(LiveBuyState.SUBMITTING_BUY_ONCE)
        if submit_fast:
            self._mark_submit_fast_timing(
                "submission_intent_started",
                "SUBMIT_FAST_SUBMISSION_INTENT_STARTED",
                "Submit-fast-path submission intent recording started.",
                target_id="buy.confirm_button",
            )
        self.guard.prepare_confirmation(
            target_id="buy.confirm_button",
            price_base_value=self.current_max_price.base_value,
        )
        self.submission_intent_recorded_at = self.clock()
        self._set_submit_fast_time("submission_intent_recorded")
        self._emit(
            "SUBMISSION_INTENT_RECORDED",
            "Single BUY submission intent persisted before confirmation click.",
            target_id="buy.confirm_button",
            result="intent_persisted",
            metadata={"submission_guard": self.guard.to_dict()},
        )
        if submit_fast:
            self._emit(
                "SUBMIT_FAST_SUBMISSION_INTENT_RECORDED",
                "Submit-fast-path submission intent was recorded before confirm.",
                target_id="buy.confirm_button",
                result="intent_persisted",
                metadata=self._submit_fast_timing_metadata(),
            )
            if self.config.submit_fast_path.defer_noncritical_flush:
                self._emit(
                    "SUBMIT_FAST_NONCRITICAL_FLUSH_DEFERRED",
                    "Submit-fast-path deferred noncritical flushes until after BUY_CONFIRM_CLICKED.",
                    target_id="buy.confirm_button",
                    result="deferred",
                )
            else:
                self._mark_submit_fast_timing(
                    "pre_confirm_flush_started",
                    "SUBMIT_FAST_PRE_CONFIRM_FLUSH_STARTED",
                    "Submit-fast-path pre-confirm recorder flush started.",
                    target_id="buy.confirm_button",
                )
                self.recorder.flush()
                self._mark_submit_fast_timing(
                    "pre_confirm_flush_completed",
                    "SUBMIT_FAST_PRE_CONFIRM_FLUSH_COMPLETED",
                    "Submit-fast-path pre-confirm recorder flush completed.",
                    target_id="buy.confirm_button",
                )
        else:
            self.recorder.flush()
        if submit_fast:
            self._mark_submit_fast_timing(
                "confirm_click_requested",
                "SUBMIT_FAST_CONFIRM_CLICK_REQUESTED",
                "Submit-fast-path requesting the one permitted BUY confirmation click.",
                target_id="buy.confirm_button",
            )
        self._click("buy.confirm_button")
        self.guard.record_confirmation_clicked(self.clock())
        self.buy_confirm_clicked_at = self.guard.confirmation_clicked_at
        self._set_submit_fast_time("confirm_clicked", timestamp=self.buy_confirm_clicked_at)
        self._emit(
            "BUY_CONFIRM_CLICKED",
            "BUY confirm was clicked exactly once; workflow is now verification-only.",
            target_id="buy.confirm_button",
            result="clicked_once",
            metadata={"submission_guard": self.guard.to_dict()},
        )
        self._record_buy_confirm_timing()
        if submit_fast:
            self._emit(
                "SUBMIT_FAST_CONFIRM_CLICKED",
                "Submit-fast-path BUY confirmation click completed.",
                target_id="buy.confirm_button",
                result="clicked_once",
                metadata=self._submit_fast_timing_metadata(),
            )
            self._finish_submit_fast_noncritical_flush_deferral()
            self._emit(
                "SUBMIT_FAST_TIMING_SUMMARY",
                "Submit-fast-path timing summary recorded.",
                target_id="buy.confirm_button",
                metadata=self._submit_fast_timing_metadata(),
            )
        else:
            self.recorder.flush()
        self._delay_ms(self._effective_delay_ms("after_confirm_click_ms"))

    def _record_submit_fast_confirm_button_ready_skip(self) -> None:
        self._set_submit_fast_time("confirm_button_ready_skipped")
        metadata = {
            "submit_fast_skip_confirm_button_ready": True,
            "allow_submit_fast_readiness_skip_under_50ms": (
                self.config.submit_fast_path.allow_readiness_skip_under_50ms
            ),
            "submit_fast_after_max_price_click_ms": self._submit_fast_after_max_price_click_delay_ms(),
            "risk_acknowledged": True,
            "skipped_check": "verifier.confirm_button_ready",
            "checks_still_enabled": [
                "verifier.verify_window",
                "verifier.resolve_click",
                "ClickPermission",
                "FocusGuard",
                "RegionGuard",
                "SafetyPolicy",
                "single_submit_guard",
                "SUBMISSION_INTENT_RECORDED_before_confirm",
                "_click_buy_confirm_button",
            ],
            **self._submit_fast_timing_metadata(),
        }
        self._emit(
            "SUBMIT_FAST_CONFIRM_BUTTON_READY_SKIPPED",
            "Submit-fast-path skipped confirm_button_ready() by explicit opt-in; all other dynamic pre-confirm checks remain enabled.",
            target_id="buy.confirm_button",
            result="skipped_by_explicit_opt_in",
            metadata=metadata,
        )
        if (
            self._submit_fast_after_max_price_click_delay_ms() < 50
            and self.config.submit_fast_path.allow_readiness_skip_under_50ms
        ):
            self._emit(
                "SUBMIT_FAST_CONFIRM_BUTTON_READY_SKIP_UNDER_50MS_ACKNOWLEDGED",
                "Submit-fast-path confirm readiness skip under 50ms was explicitly acknowledged.",
                target_id="buy.confirm_button",
                result="acknowledged",
                metadata={
                    "submit_fast_after_max_price_click_ms": self._submit_fast_after_max_price_click_delay_ms(),
                    "allow_submit_fast_readiness_skip_under_50ms": True,
                    **self._submit_fast_timing_metadata(),
                },
            )

    def _submit_fast_after_max_price_click_delay_ms(self) -> int:
        configured = self.config.submit_fast_path.after_max_price_click_ms
        if configured is not None:
            return int(configured)
        if self.config.submit_fast_path.force_fast_timing:
            return int(self.config.timing.after_max_price_click_ms)
        return self._effective_delay_ms("after_max_price_click_ms")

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
        self._mark_submit_fast_timing(
            "deferred_flush_started",
            "SUBMIT_FAST_DEFERRED_FLUSH_STARTED",
            "Submit-fast-path deferred flush started after BUY_CONFIRM_CLICKED.",
            target_id="buy.confirm_button",
        )
        if self.price_journal is not None:
            self.price_journal.resume_flushes(flush=True)
        self._submit_fast_defer_noncritical_flush_active = False
        self.recorder.flush()
        self._mark_submit_fast_timing(
            "deferred_flush_completed",
            "SUBMIT_FAST_DEFERRED_FLUSH_COMPLETED",
            "Submit-fast-path deferred flush completed after BUY_CONFIRM_CLICKED.",
            target_id="buy.confirm_button",
        )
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
        wall_time = timestamp or self.clock()
        self.submit_fast_times[key] = wall_time
        if key not in self.submit_fast_monotonic_times:
            self.submit_fast_monotonic_times[key] = self.monotonic()

    def _submit_fast_timing_metadata(self) -> dict[str, Any]:
        return {
            "SubmitFastPathEnabled": self.config.submit_fast_path.enabled,
            "SubmitFastAfterMaxPriceClickMs": self._submit_fast_after_max_price_click_delay_ms()
            if self.config.submit_fast_path.enabled
            else None,
            "SubmitFastForceFastTiming": self.config.submit_fast_path.force_fast_timing,
            "SubmitFastDeferredFlushEnabled": self.config.submit_fast_path.defer_noncritical_flush,
            "SubmitFastSkipConfirmButtonReady": self.config.submit_fast_path.skip_confirm_button_ready,
            "SubmitFastConfirmButtonReadySkipped": "confirm_button_ready_skipped" in self.submit_fast_times,
            "SubmitFastConfirmButtonReadySkippedAt": _iso(self.submit_fast_times.get("confirm_button_ready_skipped")),
            "SubmitFastReadinessSkipUnder50msAcknowledged": (
                self.config.submit_fast_path.allow_readiness_skip_under_50ms
            ),
            "SubmitFastStaticPrecheckReadyAt": _iso(self.submit_fast_times.get("static_precheck_ready")),
            "SubmitFastPathStartedAt": _iso(self.submit_fast_times.get("path_started")),
            "SubmitFastMaxPriceClickRequestedAt": _iso(self.submit_fast_times.get("max_price_click_requested")),
            "SubmitFastMaxPriceClickExecutedAt": _iso(self.submit_fast_times.get("max_price_click_executed")),
            "SubmitFastAfterMaxPriceWaitStartedAt": _iso(self.submit_fast_times.get("after_max_price_wait_started")),
            "SubmitFastAfterMaxPriceWaitCompletedAt": _iso(self.submit_fast_times.get("after_max_price_wait_completed")),
            "SubmitFastDynamicPrecheckStartedAt": _iso(self.submit_fast_times.get("dynamic_precheck_started")),
            "SubmitFastConfirmButtonReadyStartedAt": _iso(self.submit_fast_times.get("confirm_button_ready_started")),
            "SubmitFastConfirmButtonReadyPassedAt": _iso(self.submit_fast_times.get("confirm_button_ready_passed")),
            "SubmitFastConfirmResolveStartedAt": _iso(self.submit_fast_times.get("confirm_resolve_started")),
            "SubmitFastConfirmResolveCompletedAt": _iso(self.submit_fast_times.get("confirm_resolve_completed")),
            "SubmitFastSubmissionIntentStartedAt": _iso(self.submit_fast_times.get("submission_intent_started")),
            "SubmitFastSubmissionIntentRecordedAt": _iso(self.submit_fast_times.get("submission_intent_recorded")),
            "SubmitFastPreConfirmFlushStartedAt": _iso(self.submit_fast_times.get("pre_confirm_flush_started")),
            "SubmitFastPreConfirmFlushCompletedAt": _iso(self.submit_fast_times.get("pre_confirm_flush_completed")),
            "SubmitFastConfirmClickRequestedAt": _iso(self.submit_fast_times.get("confirm_click_requested")),
            "SubmitFastConfirmClickedAt": _iso(self.submit_fast_times.get("confirm_clicked")),
            "SubmitFastDeferredFlushStartedAt": _iso(self.submit_fast_times.get("deferred_flush_started")),
            "SubmitFastDeferredFlushCompletedAt": _iso(self.submit_fast_times.get("deferred_flush_completed")),
            **self._submit_fast_delta_metadata(),
        }

    def _submit_fast_delta_metadata(self) -> dict[str, int | None]:
        confirm_button_ready_duration = (
            0
            if "confirm_button_ready_skipped" in self.submit_fast_times
            else self._ms_between_submit_fast_keys(
                "confirm_button_ready_started",
                "confirm_button_ready_passed",
            )
        )
        return {
            "MsResetDetectedToSubmitFastPathStarted": self._ms_from_reset_monotonic("path_started"),
            "MsResetDetectedToSubmitFastMaxPriceClickExecuted": self._ms_from_reset_monotonic("max_price_click_executed"),
            "MsSubmitFastMaxPriceClickToWaitCompleted": self._ms_between_submit_fast_keys(
                "max_price_click_executed",
                "after_max_price_wait_completed",
            ),
            "MsSubmitFastWaitCompletedToDynamicPrecheckStarted": self._ms_between_submit_fast_keys(
                "after_max_price_wait_completed",
                "dynamic_precheck_started",
            ),
            "MsSubmitFastDynamicPrecheckDuration": self._ms_between_submit_fast_keys(
                "dynamic_precheck_started",
                "confirm_resolve_completed",
            ),
            "MsSubmitFastConfirmButtonReadyDuration": confirm_button_ready_duration,
            "MsSubmitFastConfirmResolveDuration": self._ms_between_submit_fast_keys(
                "confirm_resolve_started",
                "confirm_resolve_completed",
            ),
            "MsSubmitFastSubmissionIntentDuration": self._ms_between_submit_fast_keys(
                "submission_intent_started",
                "submission_intent_recorded",
            ),
            "MsSubmitFastPreConfirmFlushDuration": self._ms_between_submit_fast_keys(
                "pre_confirm_flush_started",
                "pre_confirm_flush_completed",
            ),
            "MsSubmitFastConfirmClickDuration": self._ms_between_submit_fast_keys(
                "confirm_click_requested",
                "confirm_clicked",
            ),
            "MsSubmitFastMaxPriceClickToConfirmClicked": self._ms_between_submit_fast_keys(
                "max_price_click_executed",
                "confirm_clicked",
            ),
            "MsSubmitFastResetDetectedToConfirmClicked": self._ms_from_reset_monotonic("confirm_clicked"),
        }

    def _ms_from_reset_monotonic(self, key: str) -> int | None:
        if self.reset_detected_monotonic is None:
            return None
        end = self.submit_fast_monotonic_times.get(key)
        if end is None:
            return None
        return max(0, int(round((end - self.reset_detected_monotonic) * 1000)))

    def _ms_between_submit_fast_keys(self, start_key: str, end_key: str) -> int | None:
        start = self.submit_fast_monotonic_times.get(start_key)
        end = self.submit_fast_monotonic_times.get(end_key)
        if start is None or end is None:
            return None
        return max(0, int(round((end - start) * 1000)))

    def _verify_post_submit_order(self) -> LiveBuyResult:
        self.post_submit_verification_attempted = True
        self._set_state(LiveBuyState.WAITING_FOR_FAVORITE_PAGE)
        self._emit("WAITING_FOR_FAVORITE_PAGE", "Waiting without clicks for favorite-page readiness after submit.")
        if not self._wait_for_favorite_page(self.config.timing.favorite_page_timeout_ms):
            self.final_verification_result = "SUBMITTED_NOT_VERIFIED"
            self.price_journal_final_result = "SUBMITTED_NOT_VERIFIED"
            self.final_verification_at = self.clock()
            self._record_final_verification_timing("SUBMITTED_NOT_VERIFIED")
            self._emit("SUBMITTED_NOT_VERIFIED", "Favorite page was not confirmed after submission.")
            return self._finish(
                LiveBuyState.SUBMITTED_NOT_VERIFIED,
                success=False,
                stop_reason="favorite_page_timeout_after_submit",
                message="BUY may have been submitted, but favorite-page return was not verified.",
            )
        self._emit("FAVORITE_PAGE_READY", "Favorite page was confirmed after submission.")

        self._set_state(LiveBuyState.REOPENING_BUY_FOR_VERIFICATION)
        self._delay_ms(self._effective_delay_ms("post_submit_reopen_delay_ms"))
        self.buy_modal_proven_open = False
        self._click("favorite.buy_open_button")
        ready = self._wait_for_buy_window_price(
            iteration=self.iteration,
            phase="post_submit",
            raise_on_timeout=False,
        )
        if ready is None:
            self.final_verification_result = "SUBMITTED_NOT_VERIFIED"
            self.price_journal_final_result = "SUBMITTED_NOT_VERIFIED"
            self.final_verification_at = self.clock()
            self._record_final_verification_timing("SUBMITTED_NOT_VERIFIED")
            self._emit("SUBMITTED_NOT_VERIFIED", "Post-submit BUY window readiness was not established.")
            return self._finish(
                LiveBuyState.SUBMITTED_NOT_VERIFIED,
                success=False,
                stop_reason="post_submit_buy_window_unreadable",
                message="BUY was submitted once, but post-submit BUY-window readiness was not verified.",
            )
        self._set_state(LiveBuyState.VERIFYING_ORDER_ROW)
        self.order_row_read_started_at = self.clock()
        self.order_row = self._read_order_row()
        if self.order_row is None:
            self.final_verification_result = "SUBMITTED_NOT_VERIFIED"
            self.price_journal_final_result = "SUBMITTED_NOT_VERIFIED"
            self.final_verification_at = self.clock()
            self._record_final_verification_timing("SUBMITTED_NOT_VERIFIED")
            self._emit("SUBMITTED_NOT_VERIFIED", "Order-row OCR did not establish a valid row.")
            return self._finish(
                LiveBuyState.SUBMITTED_NOT_VERIFIED,
                success=False,
                stop_reason="order_row_unreadable",
                message="BUY was submitted once, but order-row OCR did not verify it.",
            )
        self.order_row_parsed_at = self.clock()
        self._record_order_row_timing()
        price_matches = self.order_row.price_base_value == self.current_max_price.base_value
        quantity_ok = self.order_row.quantity < self.config.success_quantity_less_than
        self._emit(
            "ORDER_ROW_VERIFIED",
            "Direct BUY order row was parsed for verification.",
            target_id=BUY_ORDER_ROW_TARGET,
            raw_ocr_text=self.order_row.raw_text,
            parsed_price=self.order_row.price_base_value,
            parsed_quantity=self.order_row.quantity,
            metadata={
                "price_equals_current_max_price": price_matches,
                "quantity_less_than_threshold": quantity_ok,
                "threshold": self.config.success_quantity_less_than,
                "parse_source": self.order_row.parse_source,
                "dynamic_table_scanning": "disabled",
            },
        )
        if price_matches and quantity_ok:
            self.final_verification_result = "SUCCESS"
            self.price_journal_final_result = "SUCCESS"
            self.final_verification_at = self.clock()
            self._record_final_verification_timing("SUCCESS")
            self._emit(
                "BUY_SUCCESS",
                "Submitted BUY order matches the reset price and quantity threshold.",
                target_id=BUY_ORDER_ROW_TARGET,
                raw_ocr_text=self.order_row.raw_text,
                parsed_price=self.order_row.price_base_value,
                parsed_quantity=self.order_row.quantity,
                result="success",
                metadata={
                    "reset_price": self.current_max_price.to_dict(),
                    "submitted_price": self.current_max_price.to_dict(),
                    "order_price": self.order_row.price_base_value,
                    "order_quantity": self.order_row.quantity,
                    "reset_time": self.reset_detected_at.isoformat() if self.reset_detected_at else None,
                    "submit_time": (
                        self.guard.confirmation_clicked_at.isoformat()
                        if self.guard.confirmation_clicked_at
                        else None
                    ),
                    "verify_time": self.clock().isoformat(),
                },
            )
            return self._finish(
                LiveBuyState.SUCCESS,
                success=True,
                stop_reason="buy_success",
                message="BUY order was submitted once and verified successfully.",
            )
        self.final_verification_result = "VERIFICATION_FAILED"
        self.price_journal_final_result = "VERIFICATION_FAILED"
        self.final_verification_at = self.clock()
        self._record_final_verification_timing("VERIFICATION_FAILED")
        self._emit(
            "VERIFICATION_FAILED",
            "A valid order row did not satisfy the BUY success rule.",
            target_id=BUY_ORDER_ROW_TARGET,
            raw_ocr_text=self.order_row.raw_text,
            parsed_price=self.order_row.price_base_value,
            parsed_quantity=self.order_row.quantity,
            result="verification_failed",
        )
        return self._finish(
            LiveBuyState.VERIFICATION_FAILED,
            success=False,
            stop_reason="verification_mismatch",
            message="BUY was submitted once, but the valid order row did not match the success rule.",
        )

    def _wait_for_start_window(self) -> None:
        self._set_state(LiveBuyState.WAITING_FOR_START)
        now = self.clock()
        reset, start_at = self.config.schedule.resolve(now)
        self.configured_reset_time = reset
        if self.config.schedule.is_too_late(now, reset):
            raise LiveBuyWorkflowError(
                "Configured reset time is beyond the late-start grace period; use --start-now explicitly to override."
            )
        self._emit(
            "WAITING_FOR_START",
            "Waiting for the configured start window.",
            metadata={
                "reset_time": reset.isoformat() if reset else None,
                "start_at": start_at.isoformat(),
            },
        )
        while self.clock() < start_at:
            self._check_stop()
            remaining = (start_at - self.clock()).total_seconds()
            self.sleeper(min(0.25, max(0.01, remaining)))
        self._emit("START_WINDOW_REACHED", "Configured BUY start window reached.")

    def _wait_for_game_foreground(self) -> None:
        self._set_state(LiveBuyState.WAITING_FOR_GAME_FOREGROUND)
        initial_snapshot = self.verifier.arm_for_foreground_handoff(
            favorite_row_target=self.config.row_target_id
        )
        armed_hwnd = initial_snapshot.candidate.hwnd
        timeout_ms = self.config.timing.foreground_acquire_timeout_ms
        stable_required_ms = self.config.timing.foreground_stable_ms
        poll_ms = self.config.timing.foreground_poll_ms
        self._emit(
            "WAITING_FOR_GAME_FOREGROUND",
            "Switch to FC Online now. The workflow is waiting for the armed FC Online window to become foreground.",
            metadata={
                "armed_hwnd": armed_hwnd,
                "foreground_hwnd": initial_snapshot.metadata.get("foreground_hwnd"),
                "elapsed_ms": 0,
                "stable_elapsed_ms": 0,
                "visible": initial_snapshot.candidate.visible,
                "minimized": initial_snapshot.candidate.minimized,
                "geometry_valid": True,
                "timeout_ms": timeout_ms,
                "poll_ms": poll_ms,
                "stable_ms": stable_required_ms,
            },
        )
        started = self.monotonic()
        stable_since: float | None = None
        while True:
            self._check_stop()
            now = self.monotonic()
            elapsed_ms = int((now - started) * 1000)
            if elapsed_ms > timeout_ms:
                foreground_hwnd = self.verifier.current_foreground_hwnd()
                self._emit(
                    "FOREGROUND_ACQUIRE_TIMEOUT",
                    "Timed out waiting for the armed FC Online window to become foreground.",
                    result="timeout",
                    metadata={
                        "armed_hwnd": armed_hwnd,
                        "foreground_hwnd": foreground_hwnd,
                        "elapsed_ms": elapsed_ms,
                        "stable_elapsed_ms": (
                            int((now - stable_since) * 1000) if stable_since is not None else 0
                        ),
                        "visible": None,
                        "minimized": None,
                        "geometry_valid": None,
                    },
                )
                raise LiveBuyWorkflowError(
                    "Timed out waiting for FC Online foreground handoff; no clicks were executed."
                )
            try:
                snapshot = self.verifier.verify_armed_window_for_handoff()
            except LiveBuyWorkflowError as exc:
                event_type = "ARMED_WINDOW_CHANGED" if "HWND changed" in str(exc) else "ARMED_WINDOW_INVALID"
                self._emit(
                    event_type,
                    str(exc),
                    result="blocked",
                    metadata={
                        "armed_hwnd": armed_hwnd,
                        "foreground_hwnd": self.verifier.current_foreground_hwnd(),
                        "elapsed_ms": elapsed_ms,
                        "stable_elapsed_ms": (
                            int((now - stable_since) * 1000) if stable_since is not None else 0
                        ),
                        "visible": None,
                        "minimized": None,
                        "geometry_valid": False,
                    },
                )
                raise
            foreground_hwnd = snapshot.metadata.get("foreground_hwnd")
            if snapshot.foreground:
                if stable_since is None:
                    stable_since = now
                stable_elapsed_ms = int((now - stable_since) * 1000)
            else:
                stable_since = None
                stable_elapsed_ms = 0
            self._emit(
                "FOREGROUND_POLL",
                "Foreground handoff poll.",
                metadata={
                    "armed_hwnd": armed_hwnd,
                    "foreground_hwnd": foreground_hwnd,
                    "elapsed_ms": elapsed_ms,
                    "stable_elapsed_ms": stable_elapsed_ms,
                    "visible": snapshot.candidate.visible,
                    "minimized": snapshot.candidate.minimized,
                    "geometry_valid": True,
                },
            )
            if snapshot.foreground and stable_elapsed_ms >= stable_required_ms:
                self._set_state(LiveBuyState.GAME_FOREGROUND_ACQUIRED)
                self._emit(
                    "GAME_FOREGROUND_ACQUIRED",
                    f"Armed FC Online window stayed foreground for {stable_elapsed_ms} ms.",
                    metadata={
                        "armed_hwnd": armed_hwnd,
                        "foreground_hwnd": foreground_hwnd,
                        "elapsed_ms": elapsed_ms,
                        "stable_elapsed_ms": stable_elapsed_ms,
                        "visible": snapshot.candidate.visible,
                        "minimized": snapshot.candidate.minimized,
                        "geometry_valid": True,
                    },
                )
                return
            self._delay_ms(poll_ms)

    def _wait_for_buy_window_price(
        self,
        *,
        iteration: int,
        phase: str,
        raise_on_timeout: bool = True,
    ) -> LivePriceRead | None:
        after_open_ms = self._effective_delay_ms("after_open_click_ms")
        ocr_retry_delay_ms = self._effective_delay_ms("ocr_retry_delay_ms")
        self._set_state(LiveBuyState.WAITING_FOR_BUY_WINDOW)
        self._emit(
            "WAITING_FOR_BUY_WINDOW",
            "Waiting for BUY window max-price readiness.",
            target_id=BUY_MAX_PRICE_TARGET,
            metadata={
                "after_open_click_ms": after_open_ms,
                "base_after_open_click_ms": self.config.timing.after_open_click_ms,
                "timeout_ms": self.config.timing.buy_window_open_timeout_ms,
                "buy_modal_proven_open": self.buy_modal_proven_open,
            },
        )
        self._delay_ms(after_open_ms)
        started = self.monotonic()
        attempts = 0
        max_attempts = 1 + self.config.ocr_retry_limit
        modes = ("none", "grayscale", "scale_2x", "contrast_enhance")
        while attempts < max_attempts and (self.monotonic() - started) * 1000 <= self.config.timing.buy_window_open_timeout_ms:
            self._check_stop()
            self.verifier.verify_window()
            attempts += 1
            mode = modes[min(attempts - 1, len(modes) - 1)]
            robust = attempts > 1
            fresh_capture_timestamp = self.clock().isoformat()
            decision_failure_reason: str | None = None
            decision_raw_text: str | None = None
            decision_ocr_config: str | None = None
            self._emit(
                "OCR_READ_STARTED",
                f"Fresh-frame BUY max-price readiness attempt {attempts}.",
                target_id=BUY_MAX_PRICE_TARGET,
                metadata={
                    "preprocess_mode": mode,
                    "robust_fallback": robust,
                    "attempt": attempts,
                    "fresh_capture_timestamp": fresh_capture_timestamp,
                },
            )
            if self.config.max_price_ocr_source == "digit-template":
                value, decision_read = self._read_digit_template_decision_price(
                    iteration=iteration,
                    phase=phase,
                    fresh_capture_timestamp=fresh_capture_timestamp,
                    preprocessing_mode=mode,
                    robust_fallback=robust,
                )
                self._emit_digit_template_decision(decision_read)
                decision_failure_reason = decision_read.digit_template_failure_reason
                decision_raw_text = decision_read.digit_template_text
                decision_ocr_config = "digit_template"
                self._emit(
                    "SOURCE_OCR_IGNORED_FOR_MAX_PRICE",
                    "Source OCR is ignored for BUY max-price decisions while digit-template is selected.",
                    target_id=BUY_MAX_PRICE_TARGET,
                    metadata={
                        "max_price_ocr_source": "digit-template",
                        "digit_template_shadow_enabled": self.config.digit_template_shadow_enabled,
                        "source_ocr_ran": False,
                    },
                )
            else:
                value = self.ocr_reader.read_price(
                    BUY_MAX_PRICE_TARGET,
                    preprocessing_mode=mode,
                    robust_fallback=robust,
                )
                if value is not None:
                    self._record_digit_template_shadow(
                        value,
                        iteration=iteration,
                        phase=phase,
                        fresh_capture_timestamp=fresh_capture_timestamp,
                    )
            if value is not None and value.base_value > 0 and value.parsed_type in {"price_b_suffix", "b_suffix"}:
                self.buy_modal_proven_open = True
                self._emit_price(
                    "MAX_PRICE_DECISION_READ_ACCEPTED",
                    value,
                    "BUY max-price decision read was accepted.",
                    metadata={
                        "max_price_ocr_source": self.config.max_price_ocr_source,
                        "attempt": attempts,
                        "fresh_capture_timestamp": fresh_capture_timestamp,
                        "buy_modal_proven_open": self.buy_modal_proven_open,
                    },
                )
                self._emit_price(
                    "BUY_WINDOW_READY",
                    value,
                    f"BUY window max price is ready: {value.raw_text}.",
                    metadata={
                        "attempt": attempts,
                        "fresh_capture_timestamp": fresh_capture_timestamp,
                        "preprocess_mode": mode,
                        "robust_fallback": robust,
                        "buy_modal_proven_open": self.buy_modal_proven_open,
                    },
                )
                return value
            self._emit(
                "BUY_WINDOW_NOT_READY",
                "BUY window max price is not readable yet; retrying with a fresh frame.",
                target_id=BUY_MAX_PRICE_TARGET,
                raw_ocr_text=value.raw_text if value else decision_raw_text,
                parsed_price=value.base_value if value else None,
                metadata={
                    "attempt": attempts,
                    "retry_limit": self.config.ocr_retry_limit,
                    "fresh_capture_timestamp": fresh_capture_timestamp,
                    "preprocess_mode": mode,
                    "robust_fallback": robust,
                    "max_price_ocr_source": self.config.max_price_ocr_source,
                },
            )
            self._record_failed_price_read(
                iteration=iteration,
                polling_attempt=attempts,
                raw_text=value.raw_text if value else decision_raw_text,
                failure_reason=(
                    str(value.metadata.get("decision_failure_reason"))
                    if value is not None and value.metadata.get("decision_failure_reason")
                    else decision_failure_reason or "buy_window_not_ready"
                ),
                preprocess_mode=mode,
                ocr_config=value.tesseract_config_id if value else decision_ocr_config,
                fresh_capture_timestamp=fresh_capture_timestamp,
                max_price_ocr_source=self.config.max_price_ocr_source,
                decision_text=decision_raw_text,
                decision_valid=False if self.config.max_price_ocr_source == "digit-template" else None,
                decision_failure_reason=decision_failure_reason,
            )
            if attempts < max_attempts:
                self._delay_ms(ocr_retry_delay_ms)
        self._emit(
            "BUY_WINDOW_OPEN_TIMEOUT",
            "Timed out waiting for BUY window max-price readiness.",
            target_id=BUY_MAX_PRICE_TARGET,
            result="timeout",
            metadata={
                "attempts": attempts,
                "buy_modal_proven_open": self.buy_modal_proven_open,
            },
        )
        if raise_on_timeout:
            raise LiveBuyWorkflowError("BUY window max-price readiness timed out.")
        return None

    def _read_digit_template_decision_price(
        self,
        *,
        iteration: int,
        phase: str,
        fresh_capture_timestamp: str,
        preprocessing_mode: str,
        robust_fallback: bool,
    ) -> tuple[LivePriceRead | None, DigitTemplateShadowRead]:
        if self.digit_template_decision_reader is None:
            raise LiveBuyWorkflowError("Digit-template max-price OCR source is selected but no reader is configured.")
        return self.digit_template_decision_reader.read_price(
            iteration=iteration,
            phase=phase,
            fresh_capture_timestamp=fresh_capture_timestamp,
            preprocessing_mode=preprocessing_mode,
            robust_fallback=robust_fallback,
        )

    def _emit_digit_template_decision(self, read: DigitTemplateShadowRead) -> None:
        metadata = read.to_dict()
        if read.digit_template_valid:
            event_type = "DIGIT_TEMPLATE_DECISION_READ"
            message = "Digit-template decision OCR produced a valid BUY max-price read."
            result = "parsed"
        elif read.digit_template_failure_reason in {"low_score", "ambiguous"}:
            event_type = "DIGIT_TEMPLATE_DECISION_LOW_CONFIDENCE"
            message = "Digit-template decision OCR was low confidence; retrying without source-OCR fallback."
            result = "low_confidence"
        else:
            event_type = "DIGIT_TEMPLATE_DECISION_NO_READ"
            message = "Digit-template decision OCR did not produce a valid BUY max-price read; retrying without source-OCR fallback."
            result = "no_read"
        self._emit(
            event_type,
            message,
            target_id=read.target_id,
            raw_ocr_text=read.digit_template_text,
            parsed_price=read.digit_template_base_value,
            result=result,
            metadata={
                **metadata,
                "max_price_ocr_source": "digit-template",
                "source_ocr_fallback_allowed": False,
            },
        )

    def _read_price(
        self,
        target_id: str,
        *,
        modes: tuple[str, ...],
        require_b_suffix: bool,
        timeout_ms: int,
    ) -> LivePriceRead:
        started = self.monotonic()
        attempts = 0
        max_attempts = 1 + self.config.ocr_retry_limit
        while attempts < max_attempts and (self.monotonic() - started) * 1000 <= timeout_ms:
            self._check_stop()
            self.verifier.verify_window()
            mode = modes[min(attempts, len(modes) - 1)]
            robust = attempts > 0
            self._emit(
                "OCR_READ_STARTED",
                f"Reading {target_id} with {'robust fallback' if robust else 'fast OCR'}.",
                target_id=target_id,
                metadata={"preprocess_mode": mode, "robust_fallback": robust, "attempt": attempts + 1},
            )
            value = self.ocr_reader.read_price(
                target_id,
                preprocessing_mode=mode,
                robust_fallback=robust,
            )
            if value is not None and value.base_value > 0:
                is_b_suffix = value.parsed_type in {"price_b_suffix", "b_suffix"}
                if not require_b_suffix or is_b_suffix:
                    self._emit_price("OCR_READ_SUCCEEDED", value, f"Parsed {target_id}.")
                    return value
            attempts += 1
            self._emit(
                "OCR_READ_FAILED",
                f"Could not parse a valid {target_id} value.",
                target_id=target_id,
                metadata={"attempt": attempts, "retry_limit": self.config.ocr_retry_limit},
            )
            if attempts < max_attempts:
                self._delay_ms(self.config.timing.ocr_retry_delay_ms)
        raise LiveBuyWorkflowError(f"OCR retry limit or timeout reached for {target_id}.")

    def _read_matching_price_input(self, expected: LivePriceRead) -> LivePriceRead:
        modes = ("none", "scale_2x", "grayscale_scale_2x", "contrast_enhance")
        max_attempts = 1 + self.config.ocr_retry_limit
        for attempt in range(max_attempts):
            self._check_stop()
            self.verifier.verify_window()
            mode = modes[min(attempt, len(modes) - 1)]
            value = self.ocr_reader.read_price(
                BUY_PRICE_INPUT_TARGET,
                preprocessing_mode=mode,
                robust_fallback=attempt > 0,
            )
            if value is not None and value.base_value > 0 and value.base_value == expected.base_value:
                return value
            self._emit(
                "PRICE_INPUT_MISMATCH",
                "BUY price input is empty, malformed, zero, or different from CurrentMaxPrice.",
                target_id=BUY_PRICE_INPUT_TARGET,
                raw_ocr_text=value.raw_text if value else None,
                parsed_price=value.base_value if value else None,
                metadata={"attempt": attempt + 1, "expected_base_value": expected.base_value},
            )
            if attempt + 1 < max_attempts:
                self._delay_ms(self.config.timing.ocr_retry_delay_ms)
        raise LiveBuyWorkflowError("BUY price input did not equal CurrentMaxPrice; confirm is blocked.")

    def _wait_for_price_input_verification(
        self,
        expected: LivePriceRead,
    ) -> tuple[str, LivePriceRead | None]:
        self._set_state(LiveBuyState.WAITING_FOR_PRICE_INPUT)
        self._emit(
            "WAITING_FOR_PRICE_INPUT",
            "Waiting for BUY price input to reflect the selected reset max price.",
            target_id=BUY_PRICE_INPUT_TARGET,
            metadata={
                "timeout_ms": self.config.timing.price_input_verify_timeout_ms,
                "poll_ms": self.config.timing.price_input_poll_ms,
                "stable_reads": self.config.timing.price_input_stable_reads,
                "expected_price_base": expected.base_value,
            },
        )
        self._set_state(LiveBuyState.VERIFYING_PRICE_INPUT)
        started = self.monotonic()
        attempts = 0
        stable_reads = 0
        last_matching_value: LivePriceRead | None = None
        modes = ("none", "scale_2x", "grayscale", "grayscale_scale_2x", "contrast_enhance")
        while (self.monotonic() - started) * 1000 <= self.config.timing.price_input_verify_timeout_ms:
            self._check_stop()
            self.verifier.verify_window()
            attempts += 1
            mode = modes[min(attempts - 1, len(modes) - 1)]
            robust = attempts > 1
            fresh_capture_timestamp = self.clock().isoformat()
            value = self.ocr_reader.read_price(
                BUY_PRICE_INPUT_TARGET,
                preprocessing_mode=mode,
                robust_fallback=robust,
            )
            elapsed_ms = int((self.monotonic() - started) * 1000)
            self._emit(
                "PRICE_INPUT_POLL",
                "BUY price-input verification poll.",
                target_id=BUY_PRICE_INPUT_TARGET,
                raw_ocr_text=value.raw_text if value else None,
                parsed_price=value.base_value if value else None,
                metadata={
                    "polling_attempt": attempts,
                    "elapsed_ms": elapsed_ms,
                    "preprocess_mode": mode,
                    "robust_fallback": robust,
                    "fresh_capture_timestamp": fresh_capture_timestamp,
                    "expected_price_base": expected.base_value,
                },
            )
            if value is None or value.base_value <= 0:
                self._delay_ms(self.config.timing.price_input_poll_ms)
                continue
            self._emit_price(
                "PRICE_INPUT_READ",
                value,
                "BUY price input produced a parsed positive value.",
                metadata={
                    "polling_attempt": attempts,
                    "elapsed_ms": elapsed_ms,
                    "fresh_capture_timestamp": fresh_capture_timestamp,
                    "expected_price_base": expected.base_value,
                },
            )
            if value.base_value != expected.base_value:
                self._emit_price(
                    "PRICE_INPUT_MISMATCH",
                    value,
                    "BUY price input parsed, but it does not equal CurrentMaxPrice.",
                    metadata={
                        "polling_attempt": attempts,
                        "elapsed_ms": elapsed_ms,
                        "expected_price_base": expected.base_value,
                    },
                )
                self._record_price_input_read(
                    value=value,
                    expected=expected,
                    result="PRICE_INPUT_MISMATCH",
                    polling_attempt=attempts,
                    elapsed_ms=elapsed_ms,
                    fresh_capture_timestamp=fresh_capture_timestamp,
                )
                return ("PRICE_INPUT_MISMATCH", value)
            stable_reads += 1
            last_matching_value = value
            if stable_reads >= self.config.timing.price_input_stable_reads:
                self._emit_price(
                    "PRICE_INPUT_VERIFIED",
                    value,
                    "BUY price input equals CurrentMaxPrice.",
                    metadata={
                        "polling_attempt": attempts,
                        "elapsed_ms": elapsed_ms,
                        "stable_reads": stable_reads,
                        "expected_price_base": expected.base_value,
                    },
                )
                self._record_price_input_read(
                    value=value,
                    expected=expected,
                    result="PRICE_INPUT_VERIFIED",
                    polling_attempt=attempts,
                    elapsed_ms=elapsed_ms,
                    fresh_capture_timestamp=fresh_capture_timestamp,
                )
                return ("PRICE_INPUT_VERIFIED", value)
            self._delay_ms(self.config.timing.price_input_poll_ms)
        self._emit(
            "PRICE_INPUT_VERIFY_TIMEOUT",
            "Timed out waiting for BUY price input to equal CurrentMaxPrice.",
            target_id=BUY_PRICE_INPUT_TARGET,
            result="PRICE_INPUT_NOT_VERIFIED",
            parsed_price=last_matching_value.base_value if last_matching_value else None,
            metadata={
                "polling_attempts": attempts,
                "expected_price_base": expected.base_value,
                "timeout_ms": self.config.timing.price_input_verify_timeout_ms,
            },
        )
        return ("PRICE_INPUT_NOT_VERIFIED", last_matching_value)

    def _read_order_row(self) -> LiveOrderRowRead | None:
        modes = ("scale_2x", "none", "grayscale", "grayscale_scale_2x")
        max_attempts = self.config.timing.order_row_ocr_retry_limit
        started = self.monotonic()
        for attempt in range(max_attempts):
            if (self.monotonic() - started) * 1000 > self.config.timing.post_submit_verify_timeout_ms:
                break
            self._check_stop()
            self.verifier.verify_window()
            mode = modes[min(attempt, len(modes) - 1)]
            use_split = attempt == max_attempts - 1
            self._emit(
                "OCR_READ_STARTED",
                "Reading BUY direct order row for verification.",
                target_id=BUY_ORDER_ROW_TARGET,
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
                return value
            self._emit(
                "OCR_READ_FAILED",
                "BUY direct order row could not be parsed.",
                target_id=BUY_ORDER_ROW_TARGET,
                metadata={
                    "attempt": attempt + 1,
                    "retry_limit": max_attempts,
                    "timeout_ms": self.config.timing.post_submit_verify_timeout_ms,
                    "poll_ms": self.config.timing.post_submit_verify_poll_ms,
                    "dynamic_table_scanning": "disabled",
                },
            )
            if attempt + 1 < max_attempts:
                self._delay_ms(self._effective_delay_ms("order_row_ocr_retry_delay_ms"))
        return None

    def _wait_for_favorite_page(self, timeout_ms: int) -> bool:
        started = self.monotonic()
        while (self.monotonic() - started) * 1000 <= timeout_ms:
            self._check_stop()
            if self.verifier.favorite_page_ready():
                return True
            self._delay_ms(min(100, self.config.timing.loop_delay_ms))
        return False

    def _handle_cancel_reopen_wait(self, *, reason: str) -> None:
        after_cancel_ms = self._effective_delay_ms("after_cancel_click_ms")
        self._emit(
            "CANCEL_REOPEN_DELAY_STARTED",
            f"Waiting {after_cancel_ms} ms after BUY cancel before reopening.",
            metadata={
                "reason": reason,
                "favorite_page_ready_policy": self.config.favorite_page_ready_policy,
                "after_cancel_click_ms": after_cancel_ms,
                "base_after_cancel_click_ms": self.config.timing.after_cancel_click_ms,
            },
        )
        self._delay_ms(after_cancel_ms)
        self._emit(
            "CANCEL_REOPEN_DELAY_COMPLETED",
            "Post-cancel reopen delay completed.",
            metadata={
                "reason": reason,
                "favorite_page_ready_policy": self.config.favorite_page_ready_policy,
                "after_cancel_click_ms": after_cancel_ms,
                "base_after_cancel_click_ms": self.config.timing.after_cancel_click_ms,
            },
        )
        if self.config.favorite_page_ready_policy == "delay-only":
            self._emit(
                "FAVORITE_PAGE_READINESS_SKIPPED",
                "Favorite-page verification skipped by delay-only policy; next BUY open remains guarded.",
                result="skipped",
                metadata={
                    "reason": reason,
                    "favorite_page_ready_policy": self.config.favorite_page_ready_policy,
                    "after_cancel_click_ms": after_cancel_ms,
                    "base_after_cancel_click_ms": self.config.timing.after_cancel_click_ms,
                },
            )
            return
        self._set_state(LiveBuyState.WAITING_FOR_FAVORITE_PAGE)
        self._emit("WAITING_FOR_FAVORITE_PAGE", "Waiting after cancel for favorite-page readiness.")
        if not self._wait_for_favorite_page(self.config.timing.favorite_page_timeout_ms):
            raise LiveBuyWorkflowError("Favorite page readiness was not established after cancel.")
        self._emit("FAVORITE_PAGE_READY", "Favorite page was confirmed after cancel.")

    def _click_cancel_when_modal_proven(self, *, reason: str) -> bool:
        if not self.buy_modal_proven_open:
            self.cancel_suppressed_count += 1
            self.blind_cancel_prevented = True
            self._emit(
                "CANCEL_SUPPRESSED_BUY_WINDOW_NOT_PROVEN",
                "BUY cancel click was suppressed because the BUY modal was not proven open.",
                target_id="buy.cancel_button",
                result="suppressed",
                metadata={
                    "reason": reason,
                    "buy_modal_proven_open": self.buy_modal_proven_open,
                    "cancel_suppressed_count": self.cancel_suppressed_count,
                },
            )
            return False
        self._click("buy.cancel_button")
        self.buy_modal_proven_open = False
        self._set_state(LiveBuyState.BUY_CLOSED)
        return True

    def _handle_pre_submit_buy_window_timeout(self, *, reason: str) -> bool:
        self.last_timeout_recovery_reason = reason
        if not self.buy_modal_proven_open:
            self.cancel_suppressed_count += 1
            self.blind_cancel_prevented = True
            self._emit(
                "BUY_WINDOW_OPEN_TIMEOUT_NO_CANCEL",
                "BUY window readiness timed out before modal proof; cancel will not be clicked.",
                target_id=BUY_MAX_PRICE_TARGET,
                result="timeout_no_cancel",
                metadata={
                    "reason": reason,
                    "buy_modal_proven_open": self.buy_modal_proven_open,
                    "timeout_recovery_policy": self.config.timeout_recovery.policy,
                },
            )
            self._emit(
                "CANCEL_SUPPRESSED_BUY_WINDOW_NOT_PROVEN",
                "Suppressed buy.cancel_button because the BUY modal was not proven open.",
                target_id="buy.cancel_button",
                result="suppressed",
                metadata={
                    "reason": reason,
                    "cancel_suppressed_count": self.cancel_suppressed_count,
                    "blind_cancel_prevented": self.blind_cancel_prevented,
                },
            )
        if self.config.timeout_recovery.policy == "abort":
            self._emit(
                "TIMEOUT_RECOVERY_SKIPPED",
                "Timeout row-reload recovery is disabled; aborting fail-closed.",
                result="abort_policy",
                metadata={"reason": reason},
            )
            return False
        return self._run_timeout_row_reload_recovery(reason=reason, source="timeout")

    def _run_timeout_row_reload_recovery(self, *, reason: str, source: str) -> bool:
        if self.timeout_recovery_count >= self.config.timeout_recovery.max_attempts:
            self._emit(
                "TIMEOUT_RECOVERY_EXHAUSTED",
                "Timeout row-reload recovery max attempts were exhausted.",
                result="exhausted",
                metadata={
                    "reason": reason,
                    "timeout_recovery_count": self.timeout_recovery_count,
                    "timeout_recovery_max_attempts": self.config.timeout_recovery.max_attempts,
                },
            )
            return False
        self._set_state(LiveBuyState.TIMEOUT_OR_ROW_RELOAD_RECOVERY)
        self.timeout_recovery_count += 1
        anchor_target = self.config.timeout_recovery.anchor_target_id
        target = self.config.row_target_id
        anchor_delay_ms = self.config.timing.timeout_recovery_anchor_row_delay_ms
        target_delay_ms = self._timeout_recovery_target_row_delay_ms()
        self._emit(
            "TIMEOUT_RECOVERY_STARTED",
            "Starting safe row-reload timeout recovery.",
            result=source,
            metadata={
                "reason": reason,
                "timeout_recovery_count": self.timeout_recovery_count,
                "timeout_recovery_max_attempts": self.config.timeout_recovery.max_attempts,
                "timeout_recovery_anchor_row": anchor_target,
                "timeout_recovery_target_row": target,
                "timeout_recovery_anchor_row_delay_ms": anchor_delay_ms,
                "timeout_recovery_target_row_delay_ms": target_delay_ms,
            },
        )
        self.verifier.verify_window()
        self._emit("TIMEOUT_RECOVERY_ANCHOR_ROW_CLICK_REQUESTED", "Requesting anchor row click.", target_id=anchor_target)
        self._click(anchor_target)
        self._emit("TIMEOUT_RECOVERY_ANCHOR_ROW_CLICKED", "Anchor row clicked for timeout recovery.", target_id=anchor_target)
        self._delay_ms(anchor_delay_ms)
        if anchor_target == target:
            self._emit(
                "TIMEOUT_RECOVERY_TARGET_IS_ANCHOR_ROW",
                "Configured target row is the timeout recovery anchor; duplicate row click skipped.",
                target_id=target,
                result="duplicate_skipped",
            )
        else:
            self._emit("TIMEOUT_RECOVERY_TARGET_ROW_CLICK_REQUESTED", "Requesting configured target row click.", target_id=target)
            self._click(target)
            self._emit("TIMEOUT_RECOVERY_TARGET_ROW_CLICKED", "Configured target row clicked for timeout recovery.", target_id=target)
            self._delay_ms(target_delay_ms)
        self._emit(
            "TIMEOUT_RECOVERY_COMPLETED",
            "Safe row-reload timeout recovery completed.",
            result="completed",
            metadata={
                "reason": reason,
                "timeout_recovery_count": self.timeout_recovery_count,
            },
        )
        return True

    def _handle_rejected_reset_row_reload(self) -> None:
        self.rejected_reset_recovery_count += 1
        self._emit(
            "RESET_CANDIDATE_REJECTED_RECOVERY_STARTED",
            "Rejected reset candidate recovery started.",
            result="row_reload",
            metadata={
                "rejected_reset_recovery_count": self.rejected_reset_recovery_count,
                "last_reset_candidate_reject_reason": self.reset_candidate_reject_reason,
            },
        )
        self._emit(
            "RESET_CANDIDATE_REJECTED_BUY_CLOSED",
            "BUY modal was closed before rejected-candidate row reload.",
            result="closed",
        )
        self._emit(
            "RESET_CANDIDATE_REJECTED_ROW_RELOAD_STARTED",
            "Reloading configured row after rejected reset candidate.",
            result="started",
        )
        recovered = self._run_timeout_row_reload_recovery(
            reason="reset_candidate_rejected",
            source="reset_candidate_rejected",
        )
        if not recovered:
            raise LiveBuyWorkflowError("Rejected reset candidate row-reload recovery was exhausted.")
        self._emit(
            "RESET_CANDIDATE_REJECTED_ROW_RELOAD_COMPLETED",
            "Rejected reset candidate row reload completed.",
            result="completed",
        )

    def _wait_for_reset_window_before_first_click(self) -> LiveBuyResult | None:
        bounds = self._current_reset_window_bounds()
        self.reset_window_bounds = bounds
        self._emit(
            "RESET_WINDOW_CONFIGURED",
            "Reset-window monitoring is configured.",
            metadata=self._reset_window_metadata(),
        )
        status = self._reset_window_status(bounds)
        if status == "expired":
            self.reset_window_expired = True
            self._emit(
                "RESET_WINDOW_EXPIRED",
                "Configured reset window has already expired; stopping before any click.",
                result="expired",
                metadata=self._reset_window_metadata(),
            )
            return self._finish(
                LiveBuyState.STOPPED,
                success=True,
                stop_reason="reset_window_expired",
                message="Configured reset window has already expired; no click was executed.",
            )
        if status == "before":
            self._emit(
                "WAITING_FOR_RESET_WINDOW_START",
                "Waiting until the configured reset window starts before selecting the player.",
                metadata=self._reset_window_metadata(),
            )
            while self.clock() < bounds.start_at:
                self._check_stop()
                if self.clock() >= bounds.end_at:
                    self.reset_window_expired = True
                    self._emit(
                        "RESET_WINDOW_EXPIRED",
                        "Reset window expired before monitoring could begin.",
                        result="expired",
                        metadata=self._reset_window_metadata(),
                    )
                    return self._finish(
                        LiveBuyState.STOPPED,
                        success=True,
                        stop_reason="reset_window_expired",
                        message="Reset window expired before monitoring could begin; no click was executed.",
                    )
                remaining = (bounds.start_at - self.clock()).total_seconds()
                self.sleeper(min(0.25, max(0.01, remaining)))
        self.reset_window_started = True
        self._emit(
            "RESET_WINDOW_STARTED",
            "Configured reset window is active; monitoring preparation may begin.",
            result="active",
            metadata=self._reset_window_metadata(),
        )
        return None

    def _reset_window_has_expired(self) -> bool:
        if self.reset_window_bounds is None:
            return False
        return self.clock() >= self.reset_window_bounds.end_at

    def _current_reset_window_bounds(self) -> _ResetWindowBounds:
        if not self.config.reset_window_enabled:
            raise LiveBuyWorkflowError("Reset window is not configured.")
        now = self.clock()
        start_time = _parse_reset_window_hhmm(self.config.reset_window_start or "")
        end_time = _parse_reset_window_hhmm(self.config.reset_window_end or "")
        crosses_midnight = end_time <= start_time
        if not crosses_midnight:
            return _ResetWindowBounds(
                start_at=datetime.combine(now.date(), start_time, tzinfo=now.tzinfo),
                end_at=datetime.combine(now.date(), end_time, tzinfo=now.tzinfo),
            )
        if now.time() >= start_time:
            start_date = now.date()
        elif now.time() < end_time:
            start_date = now.date() - timedelta(days=1)
        else:
            start_date = now.date()
        return _ResetWindowBounds(
            start_at=datetime.combine(start_date, start_time, tzinfo=now.tzinfo),
            end_at=datetime.combine(start_date + timedelta(days=1), end_time, tzinfo=now.tzinfo),
        )

    def _reset_window_status(self, bounds: _ResetWindowBounds) -> str:
        now = self.clock()
        if now < bounds.start_at:
            return "before"
        if now >= bounds.end_at:
            return "expired"
        return "active"

    def _reset_window_metadata(self) -> dict[str, Any]:
        return {
            "reset_window_start": self.config.reset_window_start,
            "reset_window_end": self.config.reset_window_end,
            "reset_window_active": self.config.reset_window_enabled,
            "reset_window_expired": self.reset_window_expired,
            "reset_window_start_seconds": self.config.reset_window_start_seconds,
            "reset_window_end_seconds": self.config.reset_window_end_seconds,
            "iteration_cap_enabled": self.config.timing.max_iterations > 0,
            "monitor_seconds_cap_enabled": self.config.timing.max_monitor_seconds > 0,
            "bounds": self.reset_window_bounds.to_dict() if self.reset_window_bounds else None,
            "favorite_page_ready_policy": self.config.favorite_page_ready_policy,
            "after_cancel_click_ms": self.config.timing.after_cancel_click_ms,
            "total_iterations": self.iteration,
            "total_price_reads": self.price_journal.read_sequence if self.price_journal else None,
            "timeout_recovery_policy": self.config.timeout_recovery.policy,
            "timeout_recovery_count": self.timeout_recovery_count,
            "timeout_recovery_max_attempts": self.config.timeout_recovery.max_attempts,
            "cancel_suppressed_count": self.cancel_suppressed_count,
            "blind_cancel_prevented": self.blind_cancel_prevented,
            "adaptive_pacing_enabled": self.config.adaptive_pacing.enabled,
            "adaptive_pacing_current_mode": self.adaptive_pacing_current_mode,
        }

    def _validate_timeout_recovery_anchor_target(self) -> None:
        if self.config.timeout_recovery.policy != "favorite-row-reload":
            return
        target = self.config.timeout_recovery.anchor_target_id
        try:
            self.verifier.resolve_click(target)
        except LiveBuyWorkflowError:
            self._emit(
                "TIMEOUT_RECOVERY_ANCHOR_ROW_MISSING",
                "Timeout recovery anchor row target is missing or not clickable in the fixed profile.",
                target_id=target,
                result="missing",
            )
            raise

    def _timeout_recovery_target_row_delay_ms(self) -> int:
        configured = self.config.timing.timeout_recovery_target_row_delay_ms
        if configured is not None:
            return configured
        return self._effective_delay_ms("after_row_select_ms")

    def _select_adaptive_pacing_for_iteration(self) -> None:
        pacing = self.config.adaptive_pacing
        previous = self.adaptive_pacing_current_mode
        mode = pacing.mode_for_iteration(self.iteration)
        self.adaptive_pacing_current_mode = mode
        if mode == "slow":
            self.adaptive_pacing_slow_iteration_count += 1
        else:
            self.adaptive_pacing_fast_iteration_count += 1
        if not pacing.enabled:
            return
        event_type = "ADAPTIVE_PACING_MODE_SELECTED"
        if mode == "slow" and previous != "slow":
            self._emit(
                "ADAPTIVE_PACING_SLOW_STARTED",
                "Adaptive pacing entered slow monitoring iterations.",
                result="slow",
                metadata=self._adaptive_pacing_metadata(),
            )
        elif mode == "fast" and previous == "slow":
            self._emit(
                "ADAPTIVE_PACING_SLOW_ENDED",
                "Adaptive pacing returned to fast monitoring iterations.",
                result="fast",
                metadata=self._adaptive_pacing_metadata(),
            )
            self._emit(
                "ADAPTIVE_PACING_FAST_STARTED",
                "Adaptive pacing fast monitoring iterations started.",
                result="fast",
                metadata=self._adaptive_pacing_metadata(),
            )
        self._emit(
            event_type,
            f"Adaptive pacing selected {mode} timing for iteration {self.iteration}.",
            result=mode,
            metadata=self._adaptive_pacing_metadata(),
        )
        self._emit(
            "ADAPTIVE_PACING_EFFECTIVE_TIMINGS",
            "Adaptive pacing effective monitoring delays selected.",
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
        data = {name: self._effective_delay_ms(name) for name in names}
        data["mode"] = self.adaptive_pacing_current_mode
        data["multiplier"] = self.config.adaptive_pacing.multiplier if self.adaptive_pacing_current_mode == "slow" else 1.0
        return data

    def _effective_delay_ms(self, name: str) -> int:
        value = getattr(self.config.timing, name)
        if value is None:
            return 0
        if name == "loop_delay_ms" and value == 0:
            return 0
        if name == "after_row_select_ms" and not self.config.adaptive_pacing.include_row_select:
            return int(value)
        paced_names = {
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
        }
        if name not in paced_names:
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
            last_price=self.last_max_price.base_value if self.last_max_price else None,
            current_price=self.current_max_price.base_value if self.current_max_price else None,
        )

    def _delay_ms(self, milliseconds: int) -> None:
        self._check_stop()
        self.sleeper(milliseconds / 1000.0)

    def _check_stop(self) -> None:
        if self.stop_requested() or not self.action_executor.safety_controller.can_execute_action():
            raise LiveBuyWorkflowError("Stop or emergency-stop state blocks further actions.")

    def _set_state(self, state: LiveBuyState) -> None:
        if state == self.state:
            return
        allowed = _ALLOWED_TRANSITIONS.get(self.state, set())
        if state not in allowed:
            raise LiveBuyWorkflowError(
                f"Invalid live BUY state transition: {self.state.value} -> {state.value}."
            )
        self.state = state
        self.state_history.append(state)

    def _set_terminal_nonfinish_state(self, state: LiveBuyState) -> None:
        self.state = state
        self.state_history.append(state)

    def _record_baseline_price(self, value: LivePriceRead) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_baseline(value)
        self._emit(
            "MAX_PRICE_BASELINE_RECORDED",
            "Baseline max-price read was written to the price-read journal.",
            target_id=value.target_id,
            raw_ocr_text=value.raw_text,
            parsed_price=value.base_value,
            metadata=record.to_dict(),
        )
        self._emit(
            "PRICE_READ_JOURNAL_FLUSHED",
            "Price-read journal flushed after baseline record.",
            metadata={"record_type": record.record_type, "log_path": str(self.price_journal.actual_log_path) if self.price_journal.actual_log_path else None},
        )

    def _record_current_price(
        self,
        value: LivePriceRead,
        *,
        comparison_result: str,
        elapsed_monitor_ms: int,
    ) -> None:
        if self.price_journal is None or self.last_max_price is None:
            return
        record = self.price_journal.record_current(
            value=value,
            last_value=self.last_max_price,
            iteration=self.iteration,
            elapsed_monitor_ms=elapsed_monitor_ms,
            comparison_result=comparison_result,
            fresh_capture_timestamp=self.clock().isoformat(),
            submission_attempted=self.guard.submission_attempted,
            confirmation_click_count=self.guard.confirmation_click_count,
        )
        self._emit(
            "MAX_PRICE_READ_RECORDED",
            "Current max-price read was written to the price-read journal.",
            target_id=value.target_id,
            raw_ocr_text=value.raw_text,
            parsed_price=value.base_value,
            result=comparison_result,
            metadata=record.to_dict(),
        )
        self._emit(
            "PRICE_READ_JOURNAL_FLUSHED",
            "Price-read journal flushed after current-price record.",
            metadata={"read_sequence": record.read_sequence, "log_path": str(self.price_journal.actual_log_path) if self.price_journal.actual_log_path else None},
        )

    def _record_reset_price_click_intent(self, value: LivePriceRead) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_reset_price_click_intent(
            value=value,
            selection_attempted=self.reset_selection_guard.selection_attempted,
            selection_click_count=self.reset_selection_guard.selection_click_count,
            submission_attempted=self.guard.submission_attempted,
            confirmation_click_count=self.guard.confirmation_click_count,
        )
        self._emit_journal_flush_or_deferred(
            "Price-read journal flushed after reset-price click intent.",
            target_id="buy.max_price_click",
            parsed_price=value.base_value,
            metadata=record.to_dict(),
        )

    def _record_reset_price_clicked(self, value: LivePriceRead) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_reset_price_clicked(
            value=value,
            selection_attempted=self.reset_selection_guard.selection_attempted,
            selection_click_count=self.reset_selection_guard.selection_click_count,
            submission_attempted=self.guard.submission_attempted,
            confirmation_click_count=self.guard.confirmation_click_count,
        )
        self._emit_journal_flush_or_deferred(
            "Price-read journal flushed after reset-price click.",
            target_id="buy.max_price_click",
            parsed_price=value.base_value,
            metadata=record.to_dict(),
        )

    def _record_price_input_read(
        self,
        *,
        value: LivePriceRead,
        expected: LivePriceRead,
        result: str,
        polling_attempt: int,
        elapsed_ms: int,
        fresh_capture_timestamp: str,
    ) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_price_input_read(
            value=value,
            expected=expected,
            result=result,
            polling_attempt=polling_attempt,
            elapsed_ms=elapsed_ms,
            fresh_capture_timestamp=fresh_capture_timestamp,
            selection_attempted=self.reset_selection_guard.selection_attempted,
            selection_click_count=self.reset_selection_guard.selection_click_count,
            submission_attempted=self.guard.submission_attempted,
            confirmation_click_count=self.guard.confirmation_click_count,
        )
        self._emit(
            "PRICE_READ_JOURNAL_FLUSHED",
            "Price-read journal flushed after price-input read.",
            target_id=BUY_PRICE_INPUT_TARGET,
            parsed_price=value.base_value,
            result=result,
            metadata=record.to_dict(),
        )

    def _record_failed_price_read(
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
    ) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_failed_attempt(
            iteration=iteration,
            polling_attempt=polling_attempt,
            raw_text=raw_text,
            failure_reason=failure_reason,
            preprocess_mode=preprocess_mode,
            ocr_config=ocr_config,
            fresh_capture_timestamp=fresh_capture_timestamp,
            max_price_ocr_source=max_price_ocr_source,
            decision_text=decision_text,
            decision_valid=decision_valid,
            decision_failure_reason=decision_failure_reason,
        )
        self._emit(
            "MAX_PRICE_READ_FAILED",
            "A max-price OCR readiness attempt failed.",
            target_id=BUY_MAX_PRICE_TARGET,
            raw_ocr_text=raw_text,
            metadata=record.to_dict(),
        )

    def _record_reset_timing_started(self, validation: dict[str, Any]) -> None:
        if self.price_journal is None or self.last_max_price is None or self.current_max_price is None:
            return
        record = self.price_journal.record_timing(
            record_type="RESET_TIMING_STARTED",
            iteration=self.iteration,
            metadata={
                "current_raw": self.current_max_price.raw_text,
                "current_base_value": self.current_max_price.base_value,
                "last_raw": self.last_max_price.raw_text,
                "last_base_value": self.last_max_price.base_value,
                "reset_ratio": validation.get("reset_ratio"),
            },
        )
        self._emit(
            "PRICE_READ_JOURNAL_FLUSHED",
            "Price-read journal flushed after reset timing start.",
            metadata=record.to_dict(),
        )

    def _record_reset_candidate_timing(self) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_timing(
            record_type="RESET_CANDIDATE_TIMING",
            iteration=self.iteration,
            metadata={
                "ms_from_reset_detected": _ms_between(self.reset_detected_at, self.reset_candidate_validated_at),
                "reset_candidate_valid": self.reset_candidate_valid,
                "reset_candidate_reject_reason": self.reset_candidate_reject_reason,
            },
        )
        self._emit(
            "PRICE_READ_JOURNAL_FLUSHED",
            "Price-read journal flushed after reset candidate timing.",
            metadata=record.to_dict(),
        )

    def _record_reset_price_click_timing(self) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_timing(
            record_type="RESET_PRICE_CLICK_TIMING",
            iteration=self.iteration,
            metadata={
                "ms_from_reset_detected": _ms_between(self.reset_detected_at, self.max_price_clicked_at),
                "click_count": self.reset_selection_guard.selection_click_count,
            },
        )
        self._emit_journal_flush_or_deferred(
            "Price-read journal flushed after reset-price click timing.",
            metadata=record.to_dict(),
        )

    def _record_buy_confirm_timing(self) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_timing(
            record_type="BUY_CONFIRM_TIMING",
            iteration=self.iteration,
            metadata={
                "ms_from_reset_detected": _ms_between(self.reset_detected_at, self.buy_confirm_clicked_at),
                "ms_from_max_price_click": _ms_between(self.max_price_clicked_at, self.buy_confirm_clicked_at),
                "confirmation_click_count": self.guard.confirmation_click_count,
            },
        )
        self._emit_journal_flush_or_deferred(
            "Price-read journal flushed after BUY confirm timing.",
            metadata=record.to_dict(),
        )

    def _emit_journal_flush_or_deferred(
        self,
        message: str,
        *,
        target_id: str | None = None,
        parsed_price: int | None = None,
        metadata: dict[str, Any],
    ) -> None:
        if self._submit_fast_defer_noncritical_flush_active:
            self._emit(
                "SUBMIT_FAST_NONCRITICAL_FLUSH_DEFERRED",
                "Submit-fast-path deferred a noncritical price-read journal flush.",
                target_id=target_id,
                parsed_price=parsed_price,
                result="deferred",
                metadata=metadata,
            )
            return
        self._emit(
            "PRICE_READ_JOURNAL_FLUSHED",
            message,
            target_id=target_id,
            parsed_price=parsed_price,
            metadata=metadata,
        )

    def _record_order_row_timing(self) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_timing(
            record_type="ORDER_ROW_TIMING",
            iteration=self.iteration,
            metadata={
                "ms_from_reset_detected": _ms_between(self.reset_detected_at, self.order_row_parsed_at),
                "ms_from_confirm": _ms_between(self.buy_confirm_clicked_at, self.order_row_parsed_at),
                "order_row_text": self.order_row.raw_text if self.order_row else None,
            },
        )
        self._emit(
            "PRICE_READ_JOURNAL_FLUSHED",
            "Price-read journal flushed after order-row timing.",
            metadata=record.to_dict(),
        )

    def _record_final_verification_timing(self, result: str) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_timing(
            record_type="FINAL_VERIFICATION_TIMING",
            iteration=self.iteration,
            metadata={
                "result": result,
                "ms_from_reset_detected": _ms_between(self.reset_detected_at, self.final_verification_at),
            },
        )
        self._emit(
            "PRICE_READ_JOURNAL_FLUSHED",
            "Price-read journal flushed after final verification timing.",
            metadata=record.to_dict(),
        )

    def _record_digit_template_shadow(
        self,
        value: LivePriceRead,
        *,
        iteration: int,
        phase: str,
        fresh_capture_timestamp: str,
    ) -> None:
        if (
            not self.config.digit_template_shadow_enabled
            or self.digit_template_shadow is None
            or not self.digit_template_shadow.enabled
        ):
            return
        read = self.digit_template_shadow.record_read(
            value,
            iteration=iteration,
            phase=phase,
            fresh_capture_timestamp=fresh_capture_timestamp,
        )
        if read is None:
            return
        event_type = "DIGIT_TEMPLATE_SHADOW_ERROR" if read.error else "DIGIT_TEMPLATE_SHADOW_READ"
        self._emit_digit_template_shadow(event_type, read)
        if read.error:
            return
        if read.agreement:
            self._emit_digit_template_shadow("DIGIT_TEMPLATE_SHADOW_AGREEMENT", read)
        elif read.conflict:
            self._emit_digit_template_shadow("DIGIT_TEMPLATE_SHADOW_CONFLICT", read)
        elif read.no_read:
            self._emit_digit_template_shadow("DIGIT_TEMPLATE_SHADOW_NO_READ", read)

    def _emit_digit_template_shadow(self, event_type: str, read: DigitTemplateShadowRead) -> None:
        if event_type == "DIGIT_TEMPLATE_SHADOW_AGREEMENT":
            message = "Digit-template shadow OCR agrees with the decision OCR source."
            result = "agreement"
        elif event_type == "DIGIT_TEMPLATE_SHADOW_CONFLICT":
            message = "Digit-template shadow OCR conflicts with the decision OCR source; live decisions are unchanged."
            result = "conflict"
        elif event_type == "DIGIT_TEMPLATE_SHADOW_NO_READ":
            message = "Digit-template shadow OCR did not produce a valid max-price read; live decisions are unchanged."
            result = "no_read"
        elif event_type == "DIGIT_TEMPLATE_SHADOW_ERROR":
            message = "Digit-template shadow OCR errored; live decisions are unchanged."
            result = "error"
        else:
            message = "Digit-template shadow OCR read completed for comparison only."
            result = "read"
        self._emit(
            event_type,
            message,
            target_id=read.target_id,
            raw_ocr_text=read.source_ocr_text,
            parsed_price=read.source_ocr_base_value,
            result=result,
            metadata=read.to_dict(),
        )

    def _write_price_journal_summary(
        self,
        *,
        final_result: str,
        stop_reason: str,
    ) -> dict[str, Any] | None:
        if self.price_journal is None:
            return None
        summary = self.price_journal.write_summary(
            workflow_stopped_at=self.clock(),
            monitoring_started_at=self.monitoring_started_at,
            baseline=self.last_max_price,
            current=self.current_max_price,
            reset_detected=self.reset_detected_at is not None,
            reset_detected_at=self.reset_detected_at,
            reset_iteration=self.reset_iteration,
            final_result=final_result,
            submission_attempted=self.guard.submission_attempted,
            confirmation_click_count=self.guard.confirmation_click_count,
            reset_price_selection_attempted=self.reset_selection_guard.selection_attempted,
            reset_price_selection_click_count=self.reset_selection_guard.selection_click_count,
            price_input=self.price_input,
            price_input_matches=(
                self.price_input.base_value == self.current_max_price.base_value
                if self.price_input is not None and self.current_max_price is not None
                else None
            ),
            reset_window_active=self.config.reset_window_enabled,
            reset_window_expired=self.reset_window_expired,
            stop_reason=stop_reason,
            total_iterations=self.iteration,
            reset_ratio=self.reset_ratio,
            reset_ratio_min=self.config.reset_ratio_min,
            reset_ratio_max=self.config.reset_ratio_max,
            reset_candidate_valid=self.reset_candidate_valid,
            reset_candidate_reject_reason=self.reset_candidate_reject_reason,
            selected_price=self.current_max_price if self.reset_selection_guard.selection_click_count else None,
            max_price_click_count=self.reset_selection_guard.selection_click_count,
            order_row=self.order_row,
            success_quantity_less_than=self.config.success_quantity_less_than,
            final_verification_result=self.final_verification_result or final_result,
            timeout_recovery_policy=self.config.timeout_recovery.policy,
            timeout_recovery_count=self.timeout_recovery_count,
            timeout_recovery_max_attempts=self.config.timeout_recovery.max_attempts,
            timeout_recovery_anchor_row=self.config.timeout_recovery.anchor_target_id,
            timeout_recovery_target_row=self.config.row_target_id,
            timeout_recovery_anchor_row_delay_ms=self.config.timing.timeout_recovery_anchor_row_delay_ms,
            timeout_recovery_target_row_delay_ms=self._timeout_recovery_target_row_delay_ms(),
            cancel_suppressed_count=self.cancel_suppressed_count,
            blind_cancel_prevented=self.blind_cancel_prevented,
            last_timeout_recovery_reason=self.last_timeout_recovery_reason,
            adaptive_pacing_enabled=self.config.adaptive_pacing.enabled,
            adaptive_pacing_fast_iterations=self.config.adaptive_pacing.fast_iterations,
            adaptive_pacing_slow_iterations=self.config.adaptive_pacing.slow_iterations,
            adaptive_pacing_slowdown_percent=self.config.adaptive_pacing.slowdown_percent,
            adaptive_pacing_multiplier=self.config.adaptive_pacing.multiplier,
            adaptive_pacing_current_mode=self.adaptive_pacing_current_mode,
            adaptive_pacing_slow_iteration_count=self.adaptive_pacing_slow_iteration_count,
            adaptive_pacing_fast_iteration_count=self.adaptive_pacing_fast_iteration_count,
            rejected_reset_recovery_count=self.rejected_reset_recovery_count,
            last_reset_candidate_reject_reason=self.reset_candidate_reject_reason,
            row_reload_on_reset_candidate_rejected=self.config.timeout_recovery.row_reload_on_reset_candidate_rejected,
            reset_candidate_validated_at=self.reset_candidate_validated_at,
            max_price_click_intent_at=self.max_price_click_intent_at,
            max_price_clicked_at=self.max_price_clicked_at,
            submission_precheck_passed_at=self.submission_precheck_passed_at,
            submission_intent_recorded_at=self.submission_intent_recorded_at,
            buy_confirm_clicked_at=self.buy_confirm_clicked_at,
            order_row_read_started_at=self.order_row_read_started_at,
            order_row_parsed_at=self.order_row_parsed_at,
            final_verification_at=self.final_verification_at,
            ms_reset_detected_to_max_price_click=_ms_between(self.reset_detected_at, self.max_price_clicked_at),
            ms_reset_detected_to_buy_confirm_click=_ms_between(self.reset_detected_at, self.buy_confirm_clicked_at),
            ms_reset_detected_to_order_row_read_started=_ms_between(self.reset_detected_at, self.order_row_read_started_at),
            ms_reset_detected_to_order_row_parsed=_ms_between(self.reset_detected_at, self.order_row_parsed_at),
            ms_reset_detected_to_final_verification=_ms_between(self.reset_detected_at, self.final_verification_at),
            ms_max_price_click_to_buy_confirm_click=_ms_between(self.max_price_clicked_at, self.buy_confirm_clicked_at),
            ms_buy_confirm_click_to_order_row_parsed=_ms_between(self.buy_confirm_clicked_at, self.order_row_parsed_at),
            submit_fast_timing=self._submit_fast_timing_metadata(),
        )
        data = summary.to_dict()
        self._emit(
            "PRICE_READ_SUMMARY_WRITTEN",
            "Price-read journal summary was written.",
            metadata=data,
        )
        return data

    def _emit_price(
        self,
        event_type: str,
        value: LivePriceRead,
        message: str,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        combined = deepcopy(metadata or {})
        combined["ocr"] = value.to_dict()
        self._emit(
            event_type,
            message,
            target_id=value.target_id,
            raw_ocr_text=value.raw_text,
            parsed_price=value.base_value,
            metadata=combined,
        )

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
            LiveBuyEvent(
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
                last_max_price=self.last_max_price.base_value if self.last_max_price else None,
                current_max_price=(
                    self.current_max_price.base_value if self.current_max_price else None
                ),
                submission_attempted=self.guard.submission_attempted,
                confirmation_click_count=self.guard.confirmation_click_count,
                message=message,
                result=result,
                diagnostic_only=not self.config.enable_real_actions,
                real_action=False,
                metadata=metadata or {},
            )
        )

    def _finish(
        self,
        state: LiveBuyState,
        *,
        success: bool,
        stop_reason: str,
        message: str,
    ) -> LiveBuyResult:
        if state != self.state:
            if state not in _TERMINAL_STATES:
                raise LiveBuyWorkflowError(f"Cannot finish in non-terminal state {state.value}.")
            self.state = state
            self.state_history.append(state)
        if self.action_executor.safety_controller.can_execute_action():
            self.action_executor.safety_controller.stop(
                reason=stop_reason,
                metadata={"run_id": self.run_id, "final_state": state.value},
            )
        price_read_summary = self._write_price_journal_summary(
            final_result=self.price_journal_final_result or state.value,
            stop_reason=stop_reason,
        )
        self._emit(
            "STOPPED" if state != LiveBuyState.SUCCESS else "SUCCESS",
            message,
            result=state.value,
        )
        if self.price_journal is not None:
            self.price_journal.close()
        if self.digit_template_shadow is not None:
            self.digit_template_shadow.close()
        return LiveBuyResult(
            run_id=self.run_id,
            mode=self.config.mode.value,
            final_state=state,
            success=success,
            stop_reason=stop_reason,
            iterations=self.iteration,
            configured_reset_time=self.configured_reset_time,
            monitoring_started_at=self.monitoring_started_at,
            reset_detected_at=self.reset_detected_at,
            last_max_price=self.last_max_price,
            current_max_price=self.current_max_price,
            price_input=self.price_input,
            order_row=self.order_row,
            success_quantity_less_than=self.config.success_quantity_less_than,
            submission_guard=self.guard,
            reset_price_selection_guard=self.reset_selection_guard,
            events=tuple(self.recorder.events),
            message=message,
            metadata={
                "config": self.config.to_dict(),
                "state_history": [item.value for item in self.state_history],
                "price_read_summary": price_read_summary,
                "reset_window": self._reset_window_metadata(),
                "timeout_recovery": {
                    "timeout_recovery_policy": self.config.timeout_recovery.policy,
                    "timeout_recovery_count": self.timeout_recovery_count,
                    "timeout_recovery_max_attempts": self.config.timeout_recovery.max_attempts,
                    "timeout_recovery_anchor_row": self.config.timeout_recovery.anchor_target_id,
                    "timeout_recovery_target_row": self.config.row_target_id,
                    "timeout_recovery_anchor_row_delay_ms": self.config.timing.timeout_recovery_anchor_row_delay_ms,
                    "timeout_recovery_target_row_delay_ms": self._timeout_recovery_target_row_delay_ms(),
                    "cancel_suppressed_count": self.cancel_suppressed_count,
                    "blind_cancel_prevented": self.blind_cancel_prevented,
                    "last_timeout_recovery_reason": self.last_timeout_recovery_reason,
                    "rejected_reset_recovery_count": self.rejected_reset_recovery_count,
                    "last_reset_candidate_reject_reason": self.reset_candidate_reject_reason,
                    "row_reload_on_reset_candidate_rejected": self.config.timeout_recovery.row_reload_on_reset_candidate_rejected,
                },
                "adaptive_pacing": self._adaptive_pacing_metadata(),
                "submit_fast_timing": self._submit_fast_timing_metadata(),
                "submit_timing": {
                    "reset_detected_at": self.reset_detected_at.isoformat() if self.reset_detected_at else None,
                    "reset_candidate_validated_at": (
                        self.reset_candidate_validated_at.isoformat()
                        if self.reset_candidate_validated_at
                        else None
                    ),
                    "max_price_click_intent_at": (
                        self.max_price_click_intent_at.isoformat()
                        if self.max_price_click_intent_at
                        else None
                    ),
                    "max_price_clicked_at": (
                        self.max_price_clicked_at.isoformat() if self.max_price_clicked_at else None
                    ),
                    "submission_precheck_passed_at": (
                        self.submission_precheck_passed_at.isoformat()
                        if self.submission_precheck_passed_at
                        else None
                    ),
                    "submission_intent_recorded_at": (
                        self.submission_intent_recorded_at.isoformat()
                        if self.submission_intent_recorded_at
                        else None
                    ),
                    "buy_confirm_clicked_at": (
                        self.buy_confirm_clicked_at.isoformat() if self.buy_confirm_clicked_at else None
                    ),
                    "order_row_read_started_at": (
                        self.order_row_read_started_at.isoformat()
                        if self.order_row_read_started_at
                        else None
                    ),
                    "order_row_parsed_at": (
                        self.order_row_parsed_at.isoformat() if self.order_row_parsed_at else None
                    ),
                    "final_verification_at": (
                        self.final_verification_at.isoformat() if self.final_verification_at else None
                    ),
                },
            },
        )


def _parse_reset_window_hhmm(value: str) -> datetime_time:
    try:
        parsed = datetime_time.fromisoformat(value)
    except ValueError as exc:
        raise LiveBuyWorkflowError("reset-window values must use HH:MM:SS format.") from exc
    if len(value.split(":")) != 3:
        raise LiveBuyWorkflowError("reset-window values must use HH:MM:SS format.")
    return parsed


def _ms_between(start: datetime | None, end: datetime | None) -> int | None:
    if start is None or end is None:
        return None
    return int((end - start).total_seconds() * 1000)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None
