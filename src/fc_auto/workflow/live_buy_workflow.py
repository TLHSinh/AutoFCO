from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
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
from fc_auto.workflow.live_buy_models import (
    BuySubmissionGuard,
    LiveBuyConfig,
    LiveBuyEvent,
    LiveBuyMode,
    LiveBuyResult,
    LiveBuyState,
    LiveBuyWorkflowError,
    LiveOrderRowRead,
    LivePriceRead,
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
    },
    LiveBuyState.READING_BASELINE_PRICE: {LiveBuyState.CLOSING_INITIAL_BUY_WINDOW},
    LiveBuyState.CLOSING_INITIAL_BUY_WINDOW: {
        LiveBuyState.WAITING_FOR_FAVORITE_PAGE,
        LiveBuyState.MONITORING_RESET,
    },
    LiveBuyState.MONITORING_RESET: {LiveBuyState.OPENING_BUY_WINDOW},
    LiveBuyState.OPENING_BUY_WINDOW: {LiveBuyState.WAITING_FOR_BUY_WINDOW},
    LiveBuyState.READING_CURRENT_PRICE: {LiveBuyState.COMPARING_PRICE},
    LiveBuyState.COMPARING_PRICE: {LiveBuyState.NO_RESET, LiveBuyState.RESET_DETECTED},
    LiveBuyState.NO_RESET: {LiveBuyState.CLOSING_BUY_WINDOW},
    LiveBuyState.CLOSING_BUY_WINDOW: {LiveBuyState.WAITING_FOR_FAVORITE_PAGE},
    LiveBuyState.RESET_DETECTED: {
        LiveBuyState.MONITOR_TEST_COMPLETED,
        LiveBuyState.SELECTING_NEW_MAX_PRICE,
    },
    LiveBuyState.MONITOR_TEST_COMPLETED: set(),
    LiveBuyState.MONITOR_TIMEOUT: set(),
    LiveBuyState.SELECTING_NEW_MAX_PRICE: {LiveBuyState.VERIFYING_PRICE_INPUT},
    LiveBuyState.VERIFYING_PRICE_INPUT: {LiveBuyState.SUBMITTING_BUY_ONCE},
    LiveBuyState.SUBMITTING_BUY_ONCE: {LiveBuyState.WAITING_FOR_FAVORITE_PAGE},
    LiveBuyState.WAITING_FOR_FAVORITE_PAGE: {
        LiveBuyState.MONITORING_RESET,
        LiveBuyState.REOPENING_BUY_FOR_VERIFICATION,
    },
    LiveBuyState.REOPENING_BUY_FOR_VERIFICATION: {LiveBuyState.VERIFYING_ORDER_ROW},
    LiveBuyState.VERIFYING_ORDER_ROW: set(),
}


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
        self.reset_iteration: int | None = None
        self.price_journal = price_journal
        self.guard = BuySubmissionGuard(
            armed_run_id=self.run_id,
            submission_allowed=self.config.submit_permission,
        )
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

        self._set_state(LiveBuyState.SELECTING_PLAYER)
        self._click(self.config.row_target_id)
        self._set_state(LiveBuyState.WAITING_FOR_PLAYER_SELECTION)
        self._delay_ms(self.config.timing.after_row_select_ms)
        self._emit(
            "PLAYER_SELECTION_SETTLED",
            f"Configured row selection delay completed after {self.config.timing.after_row_select_ms} ms.",
            target_id=self.config.row_target_id,
            metadata={
                "waited_ms": self.config.timing.after_row_select_ms,
                "selection_verification": "delay_settled",
            },
        )

        self._set_state(LiveBuyState.OPENING_INITIAL_BUY_WINDOW)
        self._click("favorite.buy_open_button")
        baseline = self._wait_for_buy_window_price(iteration=0)

        self._set_state(LiveBuyState.READING_BASELINE_PRICE)
        self.last_max_price = baseline
        self._emit_price("BASELINE_PRICE_CAPTURED", self.last_max_price, "Baseline max price captured.")
        self._record_baseline_price(self.last_max_price)

        self._set_state(LiveBuyState.CLOSING_INITIAL_BUY_WINDOW)
        self._click("buy.cancel_button")
        self._delay_ms(self.config.timing.after_cancel_click_ms)
        if self.config.mode == LiveBuyMode.CLICK_SMOKE_TEST:
            return self._finish(
                LiveBuyState.STOPPED,
                success=True,
                stop_reason="click_smoke_test_complete",
                message="Click smoke test completed without selecting or confirming a BUY order.",
            )
        self._set_state(LiveBuyState.WAITING_FOR_FAVORITE_PAGE)
        self._emit("WAITING_FOR_FAVORITE_PAGE", "Waiting after initial cancel for favorite-page readiness.")
        if not self._wait_for_favorite_page(self.config.timing.favorite_page_timeout_ms):
            raise LiveBuyWorkflowError("Favorite page readiness was not established after initial cancel.")
        self._emit("FAVORITE_PAGE_READY", "Favorite page was confirmed after initial cancel.")

        if self.config.mode == LiveBuyMode.MONITOR_TEST:
            return self._run_monitor_test()

        self._set_state(LiveBuyState.MONITORING_RESET)
        self.monitoring_started_at = self.clock()
        monitoring_started_monotonic = self.monotonic()
        self._emit("MONITORING_STARTED", "BUY reset monitoring started.")
        while True:
            self._check_stop()
            if self.iteration >= self.config.timing.max_iterations:
                self._emit("MAX_ITERATIONS_REACHED", "Maximum monitoring iterations reached before reset detection.")
                return self._finish(
                    LiveBuyState.STOPPED,
                    success=False,
                    stop_reason="max_iterations",
                    message="Maximum monitoring iterations reached before reset detection.",
                )
            if self.monotonic() - monitoring_started_monotonic >= self.config.timing.max_monitor_seconds:
                self._set_terminal_nonfinish_state(LiveBuyState.MONITOR_TIMEOUT)
                self._emit("MONITOR_TIMEOUT", "Maximum monitoring duration reached before reset detection.")
                return self._finish(
                    LiveBuyState.STOPPED,
                    success=False,
                    stop_reason="max_monitor_timeout",
                    message="Maximum monitoring duration reached before reset detection.",
                )
            self.iteration += 1
            self._emit(
                "MONITOR_ITERATION_STARTED",
                f"BUY monitoring iteration {self.iteration} started.",
                metadata={"elapsed_monitor_ms": int((self.monotonic() - monitoring_started_monotonic) * 1000)},
            )
            self.verifier.verify_window()
            if not self.verifier.favorite_page_ready():
                raise LiveBuyWorkflowError("Favorite page state is ambiguous before opening BUY.")
            self._set_state(LiveBuyState.OPENING_BUY_WINDOW)
            self._click("favorite.buy_open_button")
            current = self._wait_for_buy_window_price(iteration=self.iteration)

            self._set_state(LiveBuyState.READING_CURRENT_PRICE)
            self.current_max_price = current
            self._emit_price("CURRENT_PRICE_CAPTURED", self.current_max_price, "Current max price captured.")
            self._set_state(LiveBuyState.COMPARING_PRICE)
            comparison = (
                "NO_RESET"
                if self.current_max_price.base_value == self.last_max_price.base_value
                else "RESET_DETECTED"
            )
            self._emit(
                "PRICE_COMPARED",
                f"Compared CurrentMaxPrice with LastMaxPrice: {comparison}.",
                result=comparison,
                metadata={
                    "LastMaxPrice": self.last_max_price.to_dict(),
                    "CurrentMaxPrice": self.current_max_price.to_dict(),
                },
            )
            self._record_current_price(
                self.current_max_price,
                comparison_result=comparison,
                elapsed_monitor_ms=int((self.monotonic() - monitoring_started_monotonic) * 1000),
            )
            if self.current_max_price.base_value == self.last_max_price.base_value:
                self._set_state(LiveBuyState.NO_RESET)
                self._emit_price("NO_RESET", self.current_max_price, "Max price is unchanged.")
                self._set_state(LiveBuyState.CLOSING_BUY_WINDOW)
                self._click("buy.cancel_button")
                self._delay_ms(self.config.timing.after_cancel_click_ms)
                self._set_state(LiveBuyState.WAITING_FOR_FAVORITE_PAGE)
                self._emit("WAITING_FOR_FAVORITE_PAGE", "Waiting after cancel for favorite-page readiness.")
                if not self._wait_for_favorite_page(self.config.timing.favorite_page_timeout_ms):
                    raise LiveBuyWorkflowError("Favorite page readiness was not established after cancel.")
                self._emit("FAVORITE_PAGE_READY", "Favorite page was confirmed after cancel.")
                self._delay_ms(self.config.timing.loop_delay_ms)
                self._set_state(LiveBuyState.MONITORING_RESET)
                continue

            self._set_state(LiveBuyState.RESET_DETECTED)
            self.reset_detected_at = self.clock()
            self.reset_iteration = self.iteration
            self._emit_price(
                "RESET_DETECTED",
                self.current_max_price,
                "A changed positive max price was detected.",
                metadata={"reset_detected_monotonic": self.monotonic()},
            )
            break

        self._set_state(LiveBuyState.SELECTING_NEW_MAX_PRICE)
        self._click("buy.max_price_click")
        self._delay_ms(self.config.timing.after_max_price_click_ms)

        self._set_state(LiveBuyState.VERIFYING_PRICE_INPUT)
        self.price_input = self._read_matching_price_input(self.current_max_price)
        self._emit_price("PRICE_INPUT_VERIFIED", self.price_input, "BUY price input equals CurrentMaxPrice.")

        if not self.config.submit_permission:
            raise LiveBuyWorkflowError(
                "BUY confirmation is blocked: enable real actions, allow-submit-buy, exact token, and ARM SINGLE BUY are all required."
            )
        if not self.verifier.confirm_button_ready():
            raise LiveBuyWorkflowError("BUY confirm button state could not be established in its fixed ROI.")
        self.verifier.verify_window()
        self.price_input = self._read_matching_price_input(self.current_max_price)

        self._set_state(LiveBuyState.SUBMITTING_BUY_ONCE)
        self.guard.prepare_confirmation(
            target_id="buy.confirm_button",
            price_base_value=self.current_max_price.base_value,
        )
        self._emit(
            "SUBMISSION_INTENT_RECORDED",
            "Single BUY submission intent persisted before confirmation click.",
            target_id="buy.confirm_button",
            result="intent_persisted",
            metadata={"submission_guard": self.guard.to_dict()},
        )
        self.recorder.flush()
        try:
            self._click("buy.confirm_button")
        except Exception:
            # submission_attempted remains true and permanently prevents another request.
            raise
        self.guard.record_confirmation_clicked(self.clock())
        self._emit(
            "BUY_CONFIRM_CLICKED",
            "BUY confirm was clicked exactly once; workflow is now verification-only.",
            target_id="buy.confirm_button",
            result="clicked_once",
            metadata={"submission_guard": self.guard.to_dict()},
        )
        self.recorder.flush()
        self._delay_ms(self.config.timing.after_confirm_click_ms)

        self._set_state(LiveBuyState.WAITING_FOR_FAVORITE_PAGE)
        self._emit("WAITING_FOR_FAVORITE_PAGE", "Waiting without clicks for favorite-page readiness.")
        if not self._wait_for_favorite_page(self.config.timing.favorite_page_timeout_ms):
            self._emit("SUBMITTED_NOT_VERIFIED", "Favorite page was not confirmed after submission.")
            return self._finish(
                LiveBuyState.SUBMITTED_NOT_VERIFIED,
                success=False,
                stop_reason="favorite_page_timeout_after_submit",
                message="BUY may have been submitted, but favorite-page return was not verified.",
            )
        self._emit("FAVORITE_PAGE_READY", "Favorite page was confirmed after submission.")

        self._set_state(LiveBuyState.REOPENING_BUY_FOR_VERIFICATION)
        self._click("favorite.buy_open_button")
        self._delay_ms(self.config.timing.after_open_click_ms)
        self._set_state(LiveBuyState.VERIFYING_ORDER_ROW)
        self.order_row = self._read_order_row()
        if self.order_row is None:
            self._emit("SUBMITTED_NOT_VERIFIED", "Order-row OCR did not establish a valid row.")
            return self._finish(
                LiveBuyState.SUBMITTED_NOT_VERIFIED,
                success=False,
                stop_reason="order_row_unreadable",
                message="BUY was submitted once, but order-row OCR did not verify it.",
            )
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
            },
        )
        if price_matches and quantity_ok:
            self._emit("SUCCESS", "Submitted BUY order matches the reset price and quantity threshold.")
            return self._finish(
                LiveBuyState.SUCCESS,
                success=True,
                stop_reason="buy_success",
                message="BUY order was submitted once and verified successfully.",
            )
        self._emit("VERIFICATION_FAILED", "A valid order row did not satisfy the BUY success rule.")
        return self._finish(
            LiveBuyState.VERIFICATION_FAILED,
            success=False,
            stop_reason="verification_mismatch",
            message="BUY was submitted once, but the valid order row did not match the success rule.",
        )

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
            if self.iteration >= self.config.timing.max_iterations:
                self._emit("MAX_ITERATIONS_REACHED", "Monitor-test reached the configured iteration limit.")
                return self._finish(
                    LiveBuyState.STOPPED,
                    success=True,
                    stop_reason="max_iterations",
                    message="Monitor-test stopped at the configured iteration limit without submission.",
                )
            if elapsed_monitor_ms >= self.config.timing.max_monitor_seconds * 1000:
                self._set_terminal_nonfinish_state(LiveBuyState.MONITOR_TIMEOUT)
                self._emit("MONITOR_TIMEOUT", "Monitor-test reached the configured time limit.")
                return self._finish(
                    LiveBuyState.STOPPED,
                    success=True,
                    stop_reason="max_monitor_timeout",
                    message="Monitor-test stopped at the configured time limit without submission.",
                )
            self.iteration += 1
            self._emit(
                "MONITOR_ITERATION_STARTED",
                f"Monitor-test iteration {self.iteration} started.",
                metadata={"elapsed_monitor_ms": elapsed_monitor_ms},
            )
            self.verifier.verify_window()
            if not self.verifier.favorite_page_ready():
                raise LiveBuyWorkflowError("Favorite page state is ambiguous before opening BUY.")
            self._set_state(LiveBuyState.OPENING_BUY_WINDOW)
            self._click("favorite.buy_open_button")
            current = self._wait_for_buy_window_price(iteration=self.iteration)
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
            self._click("buy.cancel_button")
            self._delay_ms(self.config.timing.after_cancel_click_ms)
            self._set_state(LiveBuyState.WAITING_FOR_FAVORITE_PAGE)
            self._emit("WAITING_FOR_FAVORITE_PAGE", "Waiting after no-reset cancel for favorite-page readiness.")
            if not self._wait_for_favorite_page(self.config.timing.favorite_page_timeout_ms):
                raise LiveBuyWorkflowError("Favorite page readiness was not established after no-reset cancel.")
            self._emit("FAVORITE_PAGE_READY", "Favorite page was confirmed after no-reset cancel.")
            self._delay_ms(self.config.timing.loop_delay_ms)
            self._set_state(LiveBuyState.MONITORING_RESET)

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

    def _wait_for_buy_window_price(self, *, iteration: int) -> LivePriceRead:
        self._set_state(LiveBuyState.WAITING_FOR_BUY_WINDOW)
        self._emit(
            "WAITING_FOR_BUY_WINDOW",
            "Waiting for BUY window max-price readiness.",
            target_id=BUY_MAX_PRICE_TARGET,
            metadata={
                "after_open_click_ms": self.config.timing.after_open_click_ms,
                "timeout_ms": self.config.timing.buy_window_open_timeout_ms,
            },
        )
        self._delay_ms(self.config.timing.after_open_click_ms)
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
            value = self.ocr_reader.read_price(
                BUY_MAX_PRICE_TARGET,
                preprocessing_mode=mode,
                robust_fallback=robust,
            )
            if value is not None and value.base_value > 0 and value.parsed_type in {"price_b_suffix", "b_suffix"}:
                self._emit_price(
                    "BUY_WINDOW_READY",
                    value,
                    f"BUY window max price is ready: {value.raw_text}.",
                    metadata={
                        "attempt": attempts,
                        "fresh_capture_timestamp": fresh_capture_timestamp,
                        "preprocess_mode": mode,
                        "robust_fallback": robust,
                    },
                )
                return value
            self._emit(
                "BUY_WINDOW_NOT_READY",
                "BUY window max price is not readable yet; retrying with a fresh frame.",
                target_id=BUY_MAX_PRICE_TARGET,
                raw_ocr_text=value.raw_text if value else None,
                parsed_price=value.base_value if value else None,
                metadata={
                    "attempt": attempts,
                    "retry_limit": self.config.ocr_retry_limit,
                    "fresh_capture_timestamp": fresh_capture_timestamp,
                    "preprocess_mode": mode,
                    "robust_fallback": robust,
                },
            )
            self._record_failed_price_read(
                iteration=iteration,
                polling_attempt=attempts,
                raw_text=value.raw_text if value else None,
                failure_reason="buy_window_not_ready",
                preprocess_mode=mode,
                ocr_config=value.tesseract_config_id if value else None,
                fresh_capture_timestamp=fresh_capture_timestamp,
            )
            if attempts < max_attempts:
                self._delay_ms(self.config.timing.ocr_retry_delay_ms)
        self._emit(
            "BUY_WINDOW_OPEN_TIMEOUT",
            "Timed out waiting for BUY window max-price readiness.",
            target_id=BUY_MAX_PRICE_TARGET,
            result="timeout",
            metadata={"attempts": attempts},
        )
        raise LiveBuyWorkflowError("BUY window max-price readiness timed out.")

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

    def _read_order_row(self) -> LiveOrderRowRead | None:
        modes = ("scale_2x", "none", "grayscale", "grayscale_scale_2x")
        max_attempts = 1 + self.config.ocr_retry_limit
        for attempt in range(max_attempts):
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
                metadata={"attempt": attempt + 1},
            )
            if attempt + 1 < max_attempts:
                self._delay_ms(self.config.timing.ocr_retry_delay_ms)
        return None

    def _wait_for_favorite_page(self, timeout_ms: int) -> bool:
        started = self.monotonic()
        while (self.monotonic() - started) * 1000 <= timeout_ms:
            self._check_stop()
            if self.verifier.favorite_page_ready():
                return True
            self._delay_ms(min(100, self.config.timing.loop_delay_ms))
        return False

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
        )
        self._emit(
            "MAX_PRICE_READ_FAILED",
            "A max-price OCR readiness attempt failed.",
            target_id=BUY_MAX_PRICE_TARGET,
            raw_ocr_text=raw_text,
            metadata=record.to_dict(),
        )

    def _write_price_journal_summary(self, *, final_result: str) -> dict[str, Any] | None:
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
        price_read_summary = self._write_price_journal_summary(final_result=state.value)
        self._emit(
            "STOPPED" if state != LiveBuyState.SUCCESS else "SUCCESS",
            message,
            result=state.value,
        )
        if self.price_journal is not None:
            self.price_journal.close()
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
            events=tuple(self.recorder.events),
            message=message,
            metadata={
                "config": self.config.to_dict(),
                "state_history": [item.value for item in self.state_history],
                "price_read_summary": price_read_summary,
            },
        )
