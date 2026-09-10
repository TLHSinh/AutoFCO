from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time as datetime_time, timedelta
import time as time_module
from typing import Any, Callable, Protocol
from uuid import uuid4

from fc_auto.automation.action_executor import ActionExecutor
from fc_auto.domain.errors import ActionExecutorError
from fc_auto.domain.enums import LogLevel
from fc_auto.ocr.fixed_coordinate_ocr import FixedCoordinateOcrService
from fc_auto.safety.click_permission import ClickPermission
from fc_auto.safety.focus_guard import FocusGuard
from fc_auto.safety.region_guard import RegionGuard
from fc_auto.workflow.digit_template_shadow import DigitTemplateShadowRead, DigitTemplateShadowService
from fc_auto.workflow.buy_price_read_journal import BuyPriceReadJournal
from fc_auto.workflow.live_buy_models import LiveBuyWorkflowError, LiveOrderRowRead, LivePriceRead
from fc_auto.workflow.live_list_order_models import (
    ListOrderMode,
    ListOrderPriceSelectionGuard,
    ListOrderSide,
    ListOrderState,
    LiveListOrderConfig,
    LiveListOrderEvent,
    LiveListOrderResult,
    SingleOrderSubmissionGuard,
)


class ListOrderVerifier(Protocol):
    def arm_for_list_order_handoff(
        self,
        *,
        hover_target_id: str,
        reorder_target_id: str,
        side: ListOrderSide,
    ) -> Any: ...
    def verify_armed_window_for_handoff(self) -> Any: ...
    def current_foreground_hwnd(self) -> int: ...
    def verify_window(self) -> Any: ...
    def focus_provider(self) -> Any: ...
    def resolve_click(self, target_id: str) -> Any: ...
    def list_order_page_ready(self, reorder_target_id: str) -> bool: ...
    def order_confirm_button_ready(self, side: ListOrderSide) -> bool: ...


class ListOrderOcrReader(Protocol):
    def read_price(self, target_id: str, *, preprocessing_mode: str, robust_fallback: bool) -> LivePriceRead | None: ...
    def read_order_row(
        self,
        target_id: str,
        *,
        preprocessing_mode: str,
        robust_fallback: bool,
        use_split_row_fallback: bool,
    ) -> LiveOrderRowRead | None: ...


class ListOrderDigitTemplatePriceReader(Protocol):
    def read_price(
        self,
        *,
        iteration: int,
        phase: str,
        fresh_capture_timestamp: str,
    ) -> tuple[LivePriceRead | None, DigitTemplateShadowRead]: ...


class FixedCoordinateListOrderOcrReader:
    """Reads only the side-specific price and direct order-row profile targets."""

    def __init__(self, service: FixedCoordinateOcrService, *, workflow: str, title_contains: str, tolerance_px: int) -> None:
        self.service = service
        self.workflow = workflow
        self.title_contains = title_contains
        self.tolerance_px = tolerance_px

    def read_price(self, target_id: str, *, preprocessing_mode: str, robust_fallback: bool) -> LivePriceRead | None:
        report = self.service.capture_targets(
            (target_id,),
            workflow=self.workflow,
            title_contains=self.title_contains,
            verify_window=True,
            tolerance_px=self.tolerance_px,
            preprocessing_mode=preprocessing_mode,
            robust_ocr=True,
            compare_ocr_configs=robust_fallback,
            max_candidates_per_target=4 if robust_fallback else 1,
        )
        result = report.results[0]
        if not result.success or not isinstance(result.parsed_price, int) or result.parsed_price <= 0:
            return None
        values = result.metadata.get("parsed_values", {})
        preprocessing = result.metadata.get("preprocessing", {})
        return LivePriceRead(
            target_id=target_id,
            raw_text=result.raw_text,
            base_value=result.parsed_price,
            parsed_type=str(result.metadata.get("parsed_type", "price")),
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
        target_id: str,
        *,
        preprocessing_mode: str,
        robust_fallback: bool,
        use_split_row_fallback: bool,
    ) -> LiveOrderRowRead | None:
        report = self.service.capture_targets(
            (target_id,),
            workflow=self.workflow,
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


class FixedCoordinateListOrderDigitTemplatePriceReader:
    """Uses a side-specific crop with the shared validated BUY glyph library."""

    def __init__(
        self,
        service: FixedCoordinateOcrService,
        digit_template_service: DigitTemplateShadowService,
        *,
        target_id: str,
        workflow: str,
        title_contains: str,
        tolerance_px: int,
    ) -> None:
        self.service = service
        self.digit_template_service = digit_template_service
        self.target_id = target_id
        self.workflow = workflow
        self.title_contains = title_contains
        self.tolerance_px = tolerance_px

    def read_price(self, *, iteration: int, phase: str, fresh_capture_timestamp: str) -> tuple[LivePriceRead | None, DigitTemplateShadowRead]:
        crop = self.service.capture_target_crop(
            self.target_id,
            workflow=self.workflow,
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
class LiveListOrderEventRecorder:
    structured_logger: Any | None = None
    events: list[LiveListOrderEvent] = field(default_factory=list)

    def record(self, event: LiveListOrderEvent) -> None:
        self.events.append(event)
        if self.structured_logger is not None:
            self.structured_logger.log_event(
                level=LogLevel.ERROR if event.event_type in {"ERROR", "ABORTED", "CLICK_BLOCKED"} else LogLevel.INFO,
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


class GuardedListOrderClickService:
    """Preserves semantic resolution plus ClickPermission/FocusGuard/RegionGuard/SafetyPolicy."""

    def __init__(self, *, verifier: ListOrderVerifier, executor: ActionExecutor, recorder: LiveListOrderEventRecorder, workflow: "LiveListOrderWorkflow") -> None:
        self.verifier = verifier
        self.executor = executor
        self.recorder = recorder
        self.workflow = workflow

    def click(self, target_id: str) -> None:
        resolved = self.verifier.resolve_click(target_id)
        self.workflow._emit("CLICK_REQUESTED", f"CLICK {target_id}", target_id=target_id, metadata=resolved.to_dict())
        policy = self.executor.safety_policy
        if policy is None:
            raise LiveBuyWorkflowError("ActionExecutor requires an explicit SafetyPolicy.")
        self.executor.click_permission = ClickPermission(
            safety_policy=policy,
            focus_guard=FocusGuard(
                expected_target=str(resolved.window.candidate.hwnd),
                provider=self.verifier.focus_provider(),
                require_focus=True,
            ),
            region_guard=RegionGuard({target_id: resolved.as_safe_region()}),
            require_running_workflow=True,
        )
        self.workflow._emit(
            "CLICK_ALLOWED",
            "Semantic click passed window, focus, profile, region, and safety-policy checks.",
            target_id=target_id,
            metadata=resolved.to_dict(),
        )
        try:
            result = self.executor.click(
                resolved.screen_point["x"],
                resolved.screen_point["y"],
                button="left",
                metadata={"semantic_target": target_id, "armed_hwnd": resolved.window.candidate.hwnd},
                region_id=target_id,
                workflow_state=self.workflow.state.value,
                action_type="click",
            )
        except ActionExecutorError as exc:
            self.workflow._emit("CLICK_BLOCKED", str(exc), target_id=target_id, result="blocked")
            raise LiveBuyWorkflowError(str(exc)) from exc
        self.workflow._emit(
            "CLICK_EXECUTED",
            f"Executed one left click for {target_id}." if not result.dry_run else f"WOULD_CLICK {target_id}.",
            target_id=target_id,
            result="executed" if not result.dry_run else "WOULD_CLICK",
        )

    def hover(self, target_id: str) -> None:
        resolved = self.verifier.resolve_click(target_id)
        self.workflow._emit(
            "HOVER_REQUESTED",
            f"MOVE_TO {target_id}",
            target_id=target_id,
            metadata=resolved.to_dict(),
        )
        policy = self.executor.safety_policy
        if policy is None:
            raise LiveBuyWorkflowError("ActionExecutor requires an explicit SafetyPolicy.")
        self.executor.click_permission = ClickPermission(
            safety_policy=policy,
            focus_guard=FocusGuard(
                expected_target=str(resolved.window.candidate.hwnd),
                provider=self.verifier.focus_provider(),
                require_focus=True,
            ),
            region_guard=RegionGuard({target_id: resolved.as_safe_region()}),
            require_running_workflow=True,
        )
        self.workflow._emit(
            "HOVER_ALLOWED",
            "Row hover passed window, focus, profile, region, and safety-policy checks.",
            target_id=target_id,
            metadata=resolved.to_dict(),
        )
        try:
            result = self.executor.move_to(
                resolved.screen_point["x"],
                resolved.screen_point["y"],
                metadata={
                    "semantic_target": target_id,
                    "armed_hwnd": resolved.window.candidate.hwnd,
                    "hover_only": True,
                },
                region_id=target_id,
                workflow_state=self.workflow.state.value,
                action_type="move_to",
            )
        except ActionExecutorError as exc:
            self.workflow._emit("HOVER_BLOCKED", str(exc), target_id=target_id, result="blocked")
            raise LiveBuyWorkflowError(str(exc)) from exc
        self.workflow._emit(
            "HOVER_EXECUTED",
            f"Moved to {target_id} without clicking."
            if not result.dry_run
            else f"WOULD_MOVE_TO {target_id}.",
            target_id=target_id,
            result="executed" if not result.dry_run else "WOULD_MOVE_TO",
        )


class LiveListOrderWorkflow:
    """Shared modal loop for explicit List Order BUY or SELL commands."""

    def __init__(
        self,
        *,
        config: LiveListOrderConfig,
        verifier: ListOrderVerifier,
        ocr_reader: ListOrderOcrReader,
        action_executor: ActionExecutor,
        digit_template_price_reader: ListOrderDigitTemplatePriceReader | None = None,
        price_journal: BuyPriceReadJournal | None = None,
        recorder: LiveListOrderEventRecorder | None = None,
        clock: Callable[[], datetime] | None = None,
        monotonic: Callable[[], float] | None = None,
        sleeper: Callable[[float], None] | None = None,
        stop_requested: Callable[[], bool] | None = None,
        run_id: str | None = None,
    ) -> None:
        self.config = config
        self.verifier = verifier
        self.ocr_reader = ocr_reader
        self.action_executor = action_executor
        self.digit_template_price_reader = digit_template_price_reader
        self.price_journal = price_journal
        self.recorder = recorder or LiveListOrderEventRecorder()
        self.clock = clock or (lambda: datetime.now().astimezone())
        self.monotonic = monotonic or time_module.monotonic
        self.sleeper = sleeper or time_module.sleep
        self.stop_requested = stop_requested or (lambda: False)
        self.run_id = run_id or uuid4().hex
        self.state = ListOrderState.WAITING_FOR_START
        self.iteration = 0
        self.last_price: LivePriceRead | None = None
        self.current_price: LivePriceRead | None = None
        self.modal_proven_open = False
        self.monitoring_started_monotonic: float | None = None
        self.submission_guard = SingleOrderSubmissionGuard(
            armed_run_id=self.run_id,
            side=config.side,
            submission_allowed=config.submit_permission,
        )
        self.selection_guard = ListOrderPriceSelectionGuard(armed_run_id=self.run_id)
        self.clicks = GuardedListOrderClickService(
            verifier=verifier,
            executor=action_executor,
            recorder=self.recorder,
            workflow=self,
        )

    def run(self) -> LiveListOrderResult:
        try:
            return self._run()
        except KeyboardInterrupt:
            self.action_executor.safety_controller.emergency_stop(metadata={"run_id": self.run_id})
            return self._finish(ListOrderState.ABORTED_AFTER_SUBMIT if self.submission_guard.submission_attempted else ListOrderState.STOPPED, False, "emergency_stop", "Emergency stop requested.")
        except LiveBuyWorkflowError as exc:
            state = ListOrderState.ABORTED_AFTER_SUBMIT if self.submission_guard.submission_attempted else ListOrderState.ABORTED
            self._emit("ABORTED", str(exc), result=state.value)
            return self._finish(state, False, "safety_abort", str(exc))
        except Exception as exc:
            state = ListOrderState.ERROR_AFTER_SUBMIT if self.submission_guard.submission_attempted else ListOrderState.ERROR
            self.action_executor.safety_controller.fail(exc, metadata={"run_id": self.run_id})
            self._emit("ERROR", str(exc), result=state.value)
            return self._finish(state, False, "error", str(exc))
        finally:
            self.recorder.flush()
            if self.price_journal is not None:
                self.price_journal.close()
            service = getattr(self.digit_template_price_reader, "digit_template_service", None)
            if service is not None:
                service.close()

    def _run(self) -> LiveListOrderResult:
        self._set_state(ListOrderState.ARMING)
        self._emit("ARMED", f"Explicit {self.config.workflow_name} workflow armed.", metadata={"config": self.config.to_dict()})
        snapshot = self.verifier.arm_for_list_order_handoff(
            hover_target_id=self.config.hover_target_id,
            reorder_target_id=self.config.reorder_target_id,
            side=self.config.side,
        )
        self._wait_for_start_window()
        self._wait_for_game_foreground(snapshot.candidate.hwnd)
        stopped = self._wait_for_reset_window_before_first_click()
        if stopped is not None:
            return stopped
        self._set_state(ListOrderState.VERIFYING_WINDOW)
        self.verifier.verify_window()

        self._set_state(ListOrderState.OPENING_INITIAL_ORDER_WINDOW)
        self._open_order_modal(phase="initial")
        baseline = self._wait_for_modal_price(phase="baseline")
        self._set_state(ListOrderState.READING_BASELINE_PRICE)
        self.last_price = baseline
        self._emit_price("BASELINE_PRICE_RECORDED", baseline, "Baseline List Order price recorded.")
        self._record_baseline_price(baseline)
        self._cancel_proven_modal("baseline_complete")
        self.monitoring_started_monotonic = self.monotonic()

        while True:
            capped = self._check_monitor_caps()
            if capped is not None:
                return capped
            self.iteration += 1
            self._select_adaptive_mode_event()
            self._set_state(ListOrderState.OPENING_ORDER_WINDOW)
            self._open_order_modal(phase="monitor")
            current = self._wait_for_modal_price(phase="current")
            self._set_state(ListOrderState.READING_CURRENT_PRICE)
            self.current_price = current
            self._set_state(ListOrderState.COMPARING_PRICE)
            if self.last_price is None:
                raise LiveBuyWorkflowError("Baseline List Order price is unavailable.")
            comparison = "NO_RESET" if current.base_value == self.last_price.base_value else "RESET_DETECTED"
            elapsed_monitor_ms = int(
                (self.monotonic() - self.monitoring_started_monotonic) * 1000
            ) if self.monitoring_started_monotonic is not None else 0
            self._record_current_price(
                current,
                comparison_result=comparison,
                elapsed_monitor_ms=elapsed_monitor_ms,
            )
            if comparison == "NO_RESET":
                self._set_state(ListOrderState.NO_RESET)
                self._emit_price("NO_RESET", current, "Current price still equals the baseline.")
                self._cancel_proven_modal("no_reset")
                self._delay_ms(self._effective_delay_ms("loop_delay_ms"))
                continue

            ratio = current.base_value / self.last_price.base_value
            self._set_state(ListOrderState.RESET_DETECTED)
            self._emit_price("RESET_DETECTED", current, "Price changed from the baseline.", metadata={"ratio": ratio})
            if not self._reset_candidate_valid(ratio):
                self._set_state(ListOrderState.RESET_CANDIDATE_REJECTED)
                self._emit("RESET_CANDIDATE_REJECTED", "Changed price is outside configured reset-ratio bounds.", result="rejected", metadata={"ratio": ratio})
                self._cancel_proven_modal("reset_candidate_rejected")
                self._delay_ms(self._effective_delay_ms("loop_delay_ms"))
                continue
            self._emit("RESET_CANDIDATE_VALIDATED", "Changed price passed reset-ratio validation.", result="validated", metadata={"ratio": ratio})
            if self.config.mode == ListOrderMode.MONITOR_TEST:
                return self._finish(ListOrderState.STOPPED, False, "reset_detected_monitor_test", "Reset detected; monitor-test did not select a price or submit.")
            self._select_reset_price(current)
            if self.config.mode == ListOrderMode.RESET_PRICE_TEST:
                return self._finish(ListOrderState.STOPPED, False, "reset_price_selected_test", "Reset price selected exactly once; confirm remained blocked.")
            return self._submit_and_verify(current)

    def _open_order_modal(self, *, phase: str) -> None:
        opening_state = self.state
        self.modal_proven_open = False
        self._set_state(ListOrderState.HOVERING_ORDER_ROW)
        self.clicks.hover(self.config.hover_target_id)
        self._emit(
            "REORDER_BUTTON_HOVER_WAIT_STARTED",
            "Waiting briefly for the hover-only reorder button to appear.",
            target_id=self.config.reorder_target_id,
            metadata={"delay_ms": self.config.reorder_hover_delay_ms, "phase": phase},
        )
        self._delay_ms(self.config.reorder_hover_delay_ms)
        self._emit(
            "REORDER_BUTTON_HOVER_WAIT_COMPLETED",
            "Reorder-button hover wait completed; visual readiness check follows.",
            target_id=self.config.reorder_target_id,
            metadata={"delay_ms": self.config.reorder_hover_delay_ms, "phase": phase},
        )
        if self.config.skip_reorder_button_readiness:
            self._emit(
                "LIST_ORDER_REORDER_BUTTON_READY_SKIPPED",
                "Explicit opt-in skipped reorder-button template readiness after guarded hover.",
                target_id=self.config.reorder_target_id,
                metadata={
                    "phase": phase,
                    "risk_acknowledged": True,
                    "skipped_check": "verifier.list_order_page_ready",
                    "hover_delay_ms": self.config.reorder_hover_delay_ms,
                    "checks_still_enabled": [
                        "verifier.verify_window",
                        "verifier.resolve_click",
                        "ClickPermission",
                        "FocusGuard",
                        "RegionGuard",
                        "SafetyPolicy",
                        "guarded_move_to",
                        "guarded_click",
                    ],
                },
            )
        else:
            self._require_list_order_page_ready(phase)
        self._set_state(opening_state)
        self._click(self.config.reorder_target_id)

    def _wait_for_modal_price(self, *, phase: str) -> LivePriceRead:
        self._set_state(ListOrderState.WAITING_FOR_ORDER_WINDOW)
        self._delay_ms(self._effective_delay_ms("after_open_click_ms"))
        started = self.monotonic()
        attempts = 0
        max_attempts = 1 + self.config.ocr_retry_limit
        while (
            attempts < max_attempts
            and (self.monotonic() - started) * 1000 <= self.config.timing.buy_window_open_timeout_ms
        ):
            self._check_stop()
            self.verifier.verify_window()
            attempts += 1
            value: LivePriceRead | None
            if self.digit_template_price_reader is not None:
                value, diagnostic = self.digit_template_price_reader.read_price(
                    iteration=self.iteration,
                    phase=phase,
                    fresh_capture_timestamp=self.clock().isoformat(),
                )
                self._emit(
                    "DIGIT_TEMPLATE_DECISION_READ" if value else "DIGIT_TEMPLATE_DECISION_NO_READ",
                    "Digit-template price OCR completed without source-OCR fallback.",
                    target_id=self.config.price_target_id,
                    raw_ocr_text=diagnostic.digit_template_text,
                    parsed_price=diagnostic.digit_template_base_value,
                    result="parsed" if value else "no_read",
                    metadata=diagnostic.to_dict(),
                )
            else:
                value = self.ocr_reader.read_price(
                    self.config.price_target_id,
                    preprocessing_mode="grayscale_scale_2x",
                    robust_fallback=attempts > 1,
                )
            if value is not None and value.base_value > 0:
                self.modal_proven_open = True
                self._emit_price("ORDER_MODAL_PROVEN_OPEN", value, f"{self.config.side.value.upper()} modal proven open by accepted price OCR.")
                return value
            if attempts < max_attempts:
                self._delay_ms(self._effective_delay_ms("ocr_retry_delay_ms"))
        self._emit("ORDER_WINDOW_OPEN_TIMEOUT", "Timed out before modal proof; no cancel or second reorder click is allowed.", target_id=self.config.price_target_id, result="timeout", metadata={"modal_proven_open": False, "attempts": attempts})
        raise LiveBuyWorkflowError(f"{self.config.side.value.upper()} modal price readiness timed out.")

    def _cancel_proven_modal(self, reason: str) -> None:
        if not self.modal_proven_open:
            raise LiveBuyWorkflowError("Cancel is blocked because the List Order modal was not proven open.")
        self._set_state(ListOrderState.CLOSING_ORDER_WINDOW)
        self._click(self.config.cancel_target_id)
        self.modal_proven_open = False
        self._emit("ORDER_MODAL_CANCELLED", "Proven List Order modal cancelled exactly once.", target_id=self.config.cancel_target_id, metadata={"reason": reason})
        self._delay_ms(self._effective_delay_ms("after_cancel_click_ms"))

    def _select_reset_price(self, current: LivePriceRead) -> None:
        if not self.modal_proven_open:
            raise LiveBuyWorkflowError("Reset-price selection requires a proven-open modal.")
        self._set_state(ListOrderState.SELECTING_RESET_PRICE)
        self.selection_guard.prepare_selection(target_id=self.config.price_click_target_id, price_base_value=current.base_value)
        self._emit("RESET_PRICE_CLICK_INTENT", "Reset-price click intent recorded.", target_id=self.config.price_click_target_id)
        self._click(self.config.price_click_target_id)
        self.selection_guard.record_selection_clicked(self.clock())
        self._emit("RESET_PRICE_CLICKED", "Reset-price target clicked exactly once.", target_id=self.config.price_click_target_id)

    def _submit_and_verify(self, current: LivePriceRead) -> LiveListOrderResult:
        delay_ms = self.config.timing.after_max_price_click_ms
        fast = self.config.submit_fast_path
        if fast.enabled and fast.after_max_price_click_ms is not None:
            delay_ms = fast.after_max_price_click_ms
        elif not (fast.enabled and fast.force_fast_timing):
            delay_ms = self._effective_delay_ms("after_max_price_click_ms")
        self._delay_ms(delay_ms)
        self._run_dynamic_submission_precheck(current)
        self._set_state(ListOrderState.SUBMITTING_ONCE)
        self.submission_guard.prepare_confirmation(target_id=self.config.confirm_target_id, price_base_value=current.base_value)
        self._emit("SUBMISSION_INTENT_RECORDED", "Single submission intent recorded before confirmation.", target_id=self.config.confirm_target_id)
        if not (fast.enabled and fast.defer_noncritical_flush):
            self.recorder.flush()
        else:
            self._emit("SUBMIT_FAST_NONCRITICAL_FLUSH_DEFERRED", "Noncritical recorder flush deferred until after confirmation.")
        self._click(self.config.confirm_target_id)
        self.submission_guard.record_confirmation_clicked(self.clock())
        self._emit(f"{self.config.side.value.upper()}_CONFIRM_CLICKED", "Confirmation clicked exactly once after submission intent.", target_id=self.config.confirm_target_id)
        if fast.enabled and fast.defer_noncritical_flush:
            self.recorder.flush()
        self.modal_proven_open = False
        self._delay_ms(self._effective_delay_ms("after_confirm_click_ms"))
        return self._verify_post_submit(current)

    def _run_dynamic_submission_precheck(self, current: LivePriceRead) -> None:
        if self.config.mode != ListOrderMode.EXECUTE or not self.config.submit_permission:
            raise LiveBuyWorkflowError("Execute submission gates are not satisfied.")
        if not self.modal_proven_open or current.base_value <= 0:
            raise LiveBuyWorkflowError("Dynamic precheck requires a proven modal and positive current price.")
        if self.selection_guard.selection_click_count != 1:
            raise LiveBuyWorkflowError("Dynamic precheck requires exactly one reset-price click.")
        if self.submission_guard.confirmation_click_count != 0 or self.submission_guard.submission_attempted:
            raise LiveBuyWorkflowError("Dynamic precheck blocks duplicate confirmation.")
        self.verifier.verify_window()
        if self.config.submit_fast_path.skip_confirm_button_ready:
            self._emit("SUBMIT_FAST_CONFIRM_BUTTON_READY_SKIPPED", "Explicit opt-in skipped only confirm-button template readiness; all guarded click checks remain enabled.", metadata={"skipped_check": "verifier.order_confirm_button_ready", "side": self.config.side.value})
        elif not self.verifier.order_confirm_button_ready(self.config.side):
            raise LiveBuyWorkflowError(f"{self.config.side.value.upper()} confirm button is not visually ready.")
        self.verifier.resolve_click(self.config.confirm_target_id)
        self._emit("SUBMISSION_PRECHECK_PASSED", "Dynamic List Order submission precheck passed.", target_id=self.config.confirm_target_id)

    def _verify_post_submit(self, current: LivePriceRead) -> LiveListOrderResult:
        self._set_state(ListOrderState.VERIFYING_ORDER_ROW)
        self._delay_ms(self._effective_delay_ms("post_submit_reopen_delay_ms"))
        self._set_state(ListOrderState.OPENING_ORDER_WINDOW)
        self._open_order_modal(phase="post_submit")
        reopened = self._wait_for_modal_price(phase="post_submit")
        self._set_state(ListOrderState.VERIFYING_ORDER_ROW)
        deadline = self.monotonic() + self.config.timing.post_submit_verify_timeout_ms / 1000.0
        attempts = 0
        while self.monotonic() <= deadline and attempts < self.config.timing.order_row_ocr_retry_limit:
            self._check_stop()
            attempts += 1
            row = self.ocr_reader.read_order_row(
                self.config.order_row_target_id,
                preprocessing_mode="grayscale_scale_3x" if self.config.side == ListOrderSide.BUY else "scale_3x",
                robust_fallback=attempts > 1,
                use_split_row_fallback=attempts > 1,
            )
            if row is not None:
                self._emit("ORDER_ROW_READ", "Direct calibrated order-row OCR completed.", target_id=self.config.order_row_target_id, parsed_price=row.price_base_value, parsed_quantity=row.quantity, metadata={"attempt": attempts, "reopened_price": reopened.base_value})
                if row.price_base_value == current.base_value and row.quantity < int(self.config.success_quantity_less_than or 1):
                    return self._finish(ListOrderState.SUCCESS, True, "order_verified", f"{self.config.side.value.upper()} order verified at the reset price with quantity below threshold.")
            self._delay_ms(self._effective_delay_ms("order_row_ocr_retry_delay_ms"))
        return self._finish(ListOrderState.SUBMITTED_NOT_VERIFIED, False, "submitted_not_verified", "Confirmation was sent once, but direct order-row verification did not meet success criteria.")

    def _require_list_order_page_ready(self, phase: str) -> None:
        if not self.verifier.list_order_page_ready(self.config.reorder_target_id):
            raise LiveBuyWorkflowError(f"List Order page readiness was not proven during {phase}; click blocked.")
        self._emit("LIST_ORDER_PAGE_READY", "List Order page proven by ROI-constrained reorder-button template.", target_id=self.config.reorder_target_id, metadata={"phase": phase})

    def _reset_candidate_valid(self, ratio: float) -> bool:
        if self.config.reset_ratio_min is None or self.config.reset_ratio_max is None:
            return True
        return self.config.reset_ratio_min <= ratio <= self.config.reset_ratio_max

    def _check_monitor_caps(self) -> LiveListOrderResult | None:
        if self._reset_window_expired():
            return self._finish(ListOrderState.STOPPED, False, "reset_window_expired", "Reset window expired without a validated reset.")
        if self.config.timing.max_iterations and self.iteration >= self.config.timing.max_iterations:
            return self._finish(ListOrderState.STOPPED, False, "max_iterations", "Monitoring iteration limit reached without reset.")
        if self.config.timing.max_monitor_seconds and self.monitoring_started_monotonic is not None:
            if self.monotonic() - self.monitoring_started_monotonic >= self.config.timing.max_monitor_seconds:
                return self._finish(ListOrderState.STOPPED, False, "max_monitor_seconds", "Monitoring time limit reached without reset.")
        return None

    def _wait_for_reset_window_before_first_click(self) -> LiveListOrderResult | None:
        if not self.config.reset_window_enabled:
            return None
        now = self.clock()
        start_time = datetime_time.fromisoformat(self.config.reset_window_start or "")
        end_time = datetime_time.fromisoformat(self.config.reset_window_end or "")
        crosses_midnight = end_time <= start_time
        if crosses_midnight:
            start_date = now.date() if now.time() >= start_time else now.date() - timedelta(days=1)
            if end_time <= now.time() < start_time:
                start_date = now.date()
            start_at = datetime.combine(start_date, start_time, tzinfo=now.tzinfo)
            end_at = datetime.combine(start_date + timedelta(days=1), end_time, tzinfo=now.tzinfo)
        else:
            start_at = datetime.combine(now.date(), start_time, tzinfo=now.tzinfo)
            end_at = datetime.combine(now.date(), end_time, tzinfo=now.tzinfo)
        self._reset_window_end_at = end_at
        if now >= end_at:
            return self._finish(ListOrderState.STOPPED, False, "reset_window_expired", "Reset window expired before the first click.")
        while self.clock() < start_at:
            self._check_stop()
            self.sleeper(min(0.25, max(0.01, (start_at - self.clock()).total_seconds())))
        self._emit("RESET_WINDOW_STARTED", "Configured List Order reset window is active.", metadata={"start": start_at.isoformat(), "end": end_at.isoformat()})
        return None

    def _reset_window_expired(self) -> bool:
        end_at = getattr(self, "_reset_window_end_at", None)
        return bool(end_at is not None and self.clock() >= end_at)

    def _wait_for_start_window(self) -> None:
        reset_at, start_at = self.config.schedule.resolve(self.clock())
        if self.config.schedule.is_too_late(self.clock(), reset_at):
            raise LiveBuyWorkflowError("Configured reset time is outside the late-start grace period.")
        while self.clock() < start_at:
            self._check_stop()
            self.sleeper(min(0.1, max(0.0, (start_at - self.clock()).total_seconds())))

    def _wait_for_game_foreground(self, hwnd: int) -> None:
        self._set_state(ListOrderState.WAITING_FOR_GAME_FOREGROUND)
        started = self.monotonic()
        stable_since: float | None = None
        while (self.monotonic() - started) * 1000 <= self.config.timing.foreground_acquire_timeout_ms:
            self._check_stop()
            self.verifier.verify_armed_window_for_handoff()
            now = self.monotonic()
            if self.verifier.current_foreground_hwnd() == hwnd:
                stable_since = now if stable_since is None else stable_since
                if (now - stable_since) * 1000 >= self.config.timing.foreground_stable_ms:
                    return
            else:
                stable_since = None
            self._delay_ms(self.config.timing.foreground_poll_ms)
        raise LiveBuyWorkflowError("FC Online did not become stably foreground before timeout.")

    def _select_adaptive_mode_event(self) -> None:
        mode = self.config.adaptive_pacing.mode_for_iteration(max(1, self.iteration))
        self._emit("ADAPTIVE_PACING_MODE_SELECTED", f"Adaptive pacing selected {mode} timing.", result=mode)

    def _effective_delay_ms(self, name: str) -> int:
        value = int(getattr(self.config.timing, name) or 0)
        mode = self.config.adaptive_pacing.mode_for_iteration(max(1, self.iteration))
        if self.config.adaptive_pacing.enabled and mode == "slow":
            return int(round(value * self.config.adaptive_pacing.multiplier))
        return value

    def _click(self, target_id: str) -> None:
        self._check_stop()
        self.clicks.click(target_id)

    def _delay_ms(self, milliseconds: int) -> None:
        self._check_stop()
        if milliseconds:
            self.sleeper(milliseconds / 1000.0)

    def _check_stop(self) -> None:
        if self.stop_requested() or not self.action_executor.safety_controller.can_execute_action():
            raise LiveBuyWorkflowError("Stop or emergency-stop state blocks further List Order actions.")

    def _set_state(self, state: ListOrderState) -> None:
        self.state = state

    def _emit_price(self, event_type: str, value: LivePriceRead, message: str, *, metadata: dict[str, Any] | None = None) -> None:
        self._emit(event_type, message, target_id=value.target_id, raw_ocr_text=value.raw_text, parsed_price=value.base_value, metadata=metadata)

    def _record_baseline_price(self, value: LivePriceRead) -> None:
        if self.price_journal is None:
            return
        record = self.price_journal.record_baseline(value)
        self._emit(
            "PRICE_READ_BASELINE_RECORDED",
            "Baseline List Order price was written to the price-read journal.",
            target_id=value.target_id,
            raw_ocr_text=value.raw_text,
            parsed_price=value.base_value,
            metadata=record.to_dict(),
        )

    def _record_current_price(
        self,
        value: LivePriceRead,
        *,
        comparison_result: str,
        elapsed_monitor_ms: int,
    ) -> None:
        if self.price_journal is None or self.last_price is None:
            return
        record = self.price_journal.record_current(
            value=value,
            last_value=self.last_price,
            iteration=self.iteration,
            elapsed_monitor_ms=elapsed_monitor_ms,
            comparison_result=comparison_result,
            fresh_capture_timestamp=self.clock().isoformat(),
            submission_attempted=self.submission_guard.submission_attempted,
            confirmation_click_count=self.submission_guard.confirmation_click_count,
        )
        self._emit(
            "PRICE_READ_RECORDED",
            "Current List Order price was written to the price-read journal.",
            target_id=value.target_id,
            raw_ocr_text=value.raw_text,
            parsed_price=value.base_value,
            result=comparison_result,
            metadata=record.to_dict(),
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
        self.recorder.record(LiveListOrderEvent(
            run_id=self.run_id,
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            workflow=self.config.workflow_name,
            side=self.config.side.value,
            mode=self.config.mode.value,
            state=self.state.value,
            iteration=self.iteration,
            event_type=event_type,
            target_id=target_id,
            raw_ocr_text=raw_ocr_text,
            parsed_price=parsed_price,
            parsed_quantity=parsed_quantity,
            last_price=self.last_price.base_value if self.last_price else None,
            current_price=self.current_price.base_value if self.current_price else None,
            submission_attempted=self.submission_guard.submission_attempted,
            confirmation_click_count=self.submission_guard.confirmation_click_count,
            message=message,
            result=result,
            diagnostic_only=not self.config.enable_real_actions,
            real_action=self.config.enable_real_actions,
            metadata=metadata or {},
        ))

    def _finish(self, state: ListOrderState, success: bool, stop_reason: str, message: str) -> LiveListOrderResult:
        self._set_state(state)
        self._emit("WORKFLOW_FINISHED", message, result=state.value)
        return LiveListOrderResult(
            run_id=self.run_id,
            workflow=self.config.workflow_name,
            final_state=state,
            success=success,
            stop_reason=stop_reason,
            message=message,
            last_price=self.last_price.base_value if self.last_price else None,
            current_price=self.current_price.base_value if self.current_price else None,
            iteration=self.iteration,
            submission_guard=self.submission_guard.to_dict(),
            selection_guard=self.selection_guard.to_dict(),
            events=tuple(self.recorder.events),
        )
