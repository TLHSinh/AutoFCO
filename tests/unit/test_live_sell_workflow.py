from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import unittest

from fc_auto.automation.action_executor import ActionExecutor
from fc_auto.automation.keyboard_controller import KeyboardController
from fc_auto.automation.mouse_controller import MouseController
from fc_auto.automation.safety_controller import SafetyController
from fc_auto.safety.safety_policy import SafetyMode, SafetyPolicy
from fc_auto.window.dpi_awareness import DpiAwarenessService
from fc_auto.window.fixed_coordinate_profile import FixedCoordinateProfile
from fc_auto.window.game_window import GameClientBounds, GameWindowCandidate, GameWindowRect
from fc_auto.workflow.digit_template_shadow import DigitTemplateShadowRead
from fc_auto.workflow.live_buy_models import (
    AdaptivePacingConfig,
    LiveBuySchedule,
    LiveBuyTiming,
    LiveOrderRowRead,
    LivePriceRead,
    LiveBuyWorkflowError,
    SubmitFastPathConfig,
)
from fc_auto.workflow.live_sell_models import LiveSellConfig, LiveSellState
from fc_auto.workflow.live_sell_workflow import LiveSellEventRecorder, LiveSellWorkflow
from fc_auto.workflow.sell_price_read_journal import SellPriceReadJournal
from fc_auto.workflow.sell_state_verifier import SellStateVerifier


ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json"
LAPTOP_PROFILE = ROOT / "configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json"


def _candidate() -> GameWindowCandidate:
    return GameWindowCandidate(
        hwnd=100,
        title="FC ONLINE",
        class_name="FIFAKC",
        process_id=10,
        process_name="fczf.exe",
        window_rect=GameWindowRect(0, 0, 1935, 1117),
        client_bounds=GameClientBounds(
            rect=GameWindowRect(0, 0, 1920, 1080),
            origin_x=7,
            origin_y=30,
        ),
        visible=True,
        minimized=False,
    )


class _WindowProvider:
    def enumerate_windows(self, *, include_hidden: bool = False):
        return (_candidate(),)

    def get_window(self, hwnd: int):
        return _candidate() if hwnd == 100 else None

    def move_resize_window(self, hwnd: int, left: int, top: int, width: int, height: int):
        return False


class _Ready:
    def __init__(self, *, confirm_ready: bool = True) -> None:
        self.confirm_ready = confirm_ready
        self.confirm_calls = 0

    def favorite_page_ready(self, snapshot) -> bool:
        return True

    def confirm_button_ready(self, snapshot) -> bool:
        self.confirm_calls += 1
        return self.confirm_ready


class _Clock:
    def __init__(self) -> None:
        self.elapsed = 0.0
        self.base = datetime(2026, 9, 10, 12, 0, tzinfo=timezone.utc)

    def now(self) -> datetime:
        from datetime import timedelta

        return self.base + timedelta(seconds=self.elapsed)

    def monotonic(self) -> float:
        return self.elapsed

    def sleep(self, seconds: float) -> None:
        self.elapsed += seconds


class _MouseBackend:
    def __init__(self) -> None:
        self.clicks: list[tuple[int, int, str]] = []

    def move_to(self, x: int, y: int) -> None:
        return None

    def click(self, x: int, y: int, button: str) -> None:
        self.clicks.append((x, y, button))


class _OrderReader:
    def __init__(self, rows: list[LiveOrderRowRead | None] | None = None) -> None:
        self.rows = list(rows or [])
        self.calls: list[dict[str, object]] = []

    def read_order_row(self, *, preprocessing_mode: str, robust_fallback: bool, use_split_row_fallback: bool):
        self.calls.append(
            {
                "target": "sell.order_table_first_row",
                "preprocessing_mode": preprocessing_mode,
                "robust_fallback": robust_fallback,
                "use_split_row_fallback": use_split_row_fallback,
            }
        )
        return self.rows.pop(0) if self.rows else None


class _DigitReader:
    def __init__(self, values: list[LivePriceRead | None]) -> None:
        self.values = list(values)
        self.calls: list[dict[str, object]] = []

    def read_price(self, *, iteration: int, phase: str, fresh_capture_timestamp: str, preprocessing_mode: str, robust_fallback: bool):
        self.calls.append({"iteration": iteration, "phase": phase})
        value = self.values.pop(0) if self.values else None
        read = DigitTemplateShadowRead(
            target_id="sell.min_price",
            run_id="sell-test",
            iteration=iteration,
            phase=phase,
            timestamp=datetime(2026, 9, 10, tzinfo=timezone.utc),
            monotonic_timestamp=1.0,
            source_ocr_text=None,
            source_ocr_base_value=None,
            source_ocr_valid=False,
            digit_template_text=value.raw_text if value else "",
            digit_template_base_value=value.base_value if value else None,
            digit_template_valid=value is not None,
            digit_template_failure_reason=None if value else "no_read",
            digit_template_confidence=0.95 if value else 0.0,
            digit_template_latency_ms=1.0,
            agreement=False,
            conflict=False,
            no_read=value is None,
            fresh_capture_timestamp=fresh_capture_timestamp,
        )
        return value, read


def _price(raw: str, value: int) -> LivePriceRead:
    return LivePriceRead(
        target_id="sell.min_price",
        raw_text=raw,
        base_value=value,
        parsed_type="price_currency_suffix",
        confidence=0.95,
        metadata={"max_price_ocr_source": "digit-template"},
    )


def _build(
    mode: str,
    prices: list[LivePriceRead | None],
    *,
    rows: list[LiveOrderRowRead | None] | None = None,
    readiness: _Ready | None = None,
    capability: str | None = None,
    max_iterations: int = 4,
    adaptive_pacing: AdaptivePacingConfig | None = None,
    submit_fast_path: SubmitFastPathConfig | None = None,
    price_journal: SellPriceReadJournal | None = None,
):
    profile = FixedCoordinateProfile.load_from_path(PROFILE)
    provider = _WindowProvider()
    readiness = readiness or _Ready()
    verifier = SellStateVerifier(
        profile=profile,
        window_provider=provider,
        foreground_hwnd_reader=lambda: 100,
        dpi_awareness_service=DpiAwarenessService(dpi_reader=lambda hwnd: 96),
        readiness_provider=readiness,
    )
    safety = SafetyController(max_retry=100)
    safety.mark_running()
    mouse = _MouseBackend()
    executor = ActionExecutor(
        mouse_controller=MouseController(backend=mouse, dry_run=False),
        keyboard_controller=KeyboardController(dry_run=True),
        safety_controller=safety,
        safety_policy=SafetyPolicy(
            mode=SafetyMode.PRODUCTION,
            production_enabled=True,
            allowed_action_types=("click",),
        ),
        require_safety_decisions=True,
    )
    clock = _Clock()
    execute = mode == "execute"
    capability = capability or ("validated" if execute or mode == "reset-price-test" else "unvalidated")
    config = LiveSellConfig(
        mode=mode,
        favorite_row_index=3,
        schedule=LiveBuySchedule(start_now=True),
        timing=LiveBuyTiming(
            after_row_select_ms=10,
            buy_window_open_timeout_ms=100,
            after_open_click_ms=10,
            after_cancel_click_ms=10,
            after_max_price_click_ms=10,
            after_confirm_click_ms=10,
            post_submit_reopen_delay_ms=10,
            post_submit_verify_timeout_ms=100,
            post_submit_verify_poll_ms=10,
            order_row_ocr_retry_limit=1,
            order_row_ocr_retry_delay_ms=10,
            favorite_page_timeout_ms=100,
            ocr_retry_delay_ms=10,
            loop_delay_ms=10,
            max_monitor_seconds=10,
            max_iterations=max_iterations,
            foreground_acquire_timeout_ms=100,
            foreground_poll_ms=20,
            foreground_stable_ms=20,
            timeout_recovery_anchor_row_delay_ms=10,
        ),
        adaptive_pacing=adaptive_pacing or AdaptivePacingConfig(),
        submit_fast_path=submit_fast_path or SubmitFastPathConfig(),
        enable_real_actions=True,
        allow_submit_sell=execute,
        confirm_submit_token="CONFIRM_SINGLE_SELL" if execute else None,
        trusted_min_price_click_token="TRUST_SELL_MIN_PRICE_CLICK" if execute else None,
        interactive_arm_confirmed=True,
        reset_ratio_min=0.5,
        reset_ratio_max=1.5,
        workflow_capability_status=capability,
        allow_unvalidated_profile_diagnostic=mode == "monitor-test" and capability == "unvalidated",
        favorite_page_ready_policy="delay-only",
    )
    recorder = LiveSellEventRecorder()
    order_reader = _OrderReader(rows)
    workflow = LiveSellWorkflow(
        config=config,
        verifier=verifier,
        ocr_reader=order_reader,
        digit_template_decision_reader=_DigitReader(prices),
        action_executor=executor,
        recorder=recorder,
        clock=clock.now,
        monotonic=clock.monotonic,
        sleeper=clock.sleep,
        run_id="sell-test",
        price_journal=price_journal,
    )
    return workflow, recorder, readiness, order_reader


class LiveSellWorkflowTests(unittest.TestCase):
    def test_unvalidated_capability_is_monitor_diagnostic_only(self) -> None:
        with self.assertRaisesRegex(LiveBuyWorkflowError, "Unvalidated Favorite SELL"):
            LiveSellConfig(
                mode="execute",
                favorite_row_index=3,
                schedule=LiveBuySchedule(start_now=True),
                enable_real_actions=True,
                allow_submit_sell=True,
                confirm_submit_token="CONFIRM_SINGLE_SELL",
                trusted_min_price_click_token="TRUST_SELL_MIN_PRICE_CLICK",
                interactive_arm_confirmed=True,
                reset_ratio_min=0.5,
                reset_ratio_max=1.5,
                workflow_capability_status="unvalidated",
            )

    def test_direct_config_rejects_non_boolean_safety_flags(self) -> None:
        with self.assertRaisesRegex(LiveBuyWorkflowError, "allow_submit_sell must be a boolean"):
            LiveSellConfig(
                mode="monitor-test",
                favorite_row_index=3,
                schedule=LiveBuySchedule(start_now=True),
                allow_submit_sell="yes",  # type: ignore[arg-type]
                reset_ratio_min=0.5,
                reset_ratio_max=1.5,
                workflow_capability_status="unvalidated",
                allow_unvalidated_profile_diagnostic=True,
            )

    def test_monitor_detects_reset_without_min_price_or_confirm_click(self) -> None:
        workflow, recorder, _, _ = _build("monitor-test", [_price("283M", 283_000), _price("300M", 300_000)])
        result = workflow.run()
        targets = [event.target_id for event in recorder.events if event.event_type == "CLICK_EXECUTED"]
        self.assertTrue(result.success)
        self.assertNotIn("sell.min_price_click", targets)
        self.assertNotIn("sell.confirm_button", targets)
        self.assertEqual(result.submission_guard["confirmation_click_count"], 0)

    def test_reset_price_test_clicks_min_once_and_never_confirms(self) -> None:
        workflow, recorder, _, _ = _build("reset-price-test", [_price("283M", 283_000), _price("300M", 300_000)])
        result = workflow.run()
        targets = [event.target_id for event in recorder.events if event.event_type == "CLICK_EXECUTED"]
        event_types = [event.event_type for event in recorder.events]
        self.assertTrue(result.success)
        self.assertEqual(targets.count("sell.min_price_click"), 1)
        self.assertEqual(targets.count("sell.confirm_button"), 0)
        self.assertLess(event_types.index("RESET_PRICE_CLICK_INTENT_RECORDED"), event_types.index("RESET_PRICE_CLICKED"))

    def test_execute_confirms_once_and_verifies_direct_first_row(self) -> None:
        row = LiveOrderRowRead(raw_text="2 300M", price_base_value=300_000, quantity=2)
        workflow, recorder, readiness, order_reader = _build(
            "execute",
            [_price("283M", 283_000), _price("300M", 300_000), _price("300M", 300_000)],
            rows=[row],
        )
        result = workflow.run()
        targets = [event.target_id for event in recorder.events if event.event_type == "CLICK_EXECUTED"]
        event_types = [event.event_type for event in recorder.events]
        self.assertTrue(result.success)
        self.assertEqual(targets.count("sell.min_price_click"), 1)
        self.assertEqual(targets.count("sell.confirm_button"), 1)
        self.assertLess(event_types.index("SUBMISSION_INTENT_RECORDED"), event_types.index("SELL_CONFIRM_CLICKED"))
        self.assertEqual(order_reader.calls[0]["target"], "sell.order_table_first_row")
        self.assertEqual(order_reader.calls[0]["preprocessing_mode"], "scale_3x")
        self.assertGreaterEqual(readiness.confirm_calls, 1)
        self.assertFalse(any(event.target_id == "sell.price_input" for event in recorder.events))

    def test_failed_confirm_readiness_never_clicks_confirm(self) -> None:
        workflow, recorder, _, _ = _build(
            "execute",
            [_price("283M", 283_000), _price("300M", 300_000)],
            readiness=_Ready(confirm_ready=False),
        )
        result = workflow.run()
        targets = [event.target_id for event in recorder.events if event.event_type == "CLICK_EXECUTED"]
        self.assertFalse(result.success)
        self.assertEqual(targets.count("sell.min_price_click"), 1)
        self.assertEqual(targets.count("sell.confirm_button"), 0)

    def test_out_of_ratio_candidate_never_selects_or_confirms(self) -> None:
        workflow, recorder, _, _ = _build(
            "execute",
            [_price("283M", 283_000), _price("900M", 900_000)],
            max_iterations=1,
        )
        result = workflow.run()
        targets = [event.target_id for event in recorder.events if event.event_type == "CLICK_EXECUTED"]
        self.assertFalse(result.success)
        self.assertNotIn("sell.min_price_click", targets)
        self.assertNotIn("sell.confirm_button", targets)

    def test_sell_profile_targets_are_ready_and_in_bounds(self) -> None:
        for profile_path in (PROFILE, LAPTOP_PROFILE):
            profile = FixedCoordinateProfile.load_from_path(profile_path)
            findings = {(item.category, item.target_id): item for item in profile.validate_profile().findings}
            for target in (
                "sell.min_price",
                "sell.order_table_first_row",
                "favorite.sell_open_button",
                "sell.min_price_click",
                "sell.confirm_button",
                "sell.cancel_button",
            ):
                category = "ocr_region" if target in {"sell.min_price", "sell.order_table_first_row"} else "click_target"
                self.assertTrue(findings[(category, target)].valid, f"{profile_path.name}: {target}")
                self.assertEqual(findings[(category, target)].status, "ready", f"{profile_path.name}: {target}")

    def test_modal_timeout_never_blindly_clicks_cancel(self) -> None:
        workflow, recorder, _, _ = _build("monitor-test", [None, None, None, None])
        result = workflow.run()
        targets = [event.target_id for event in recorder.events if event.event_type == "CLICK_EXECUTED"]
        event_types = [event.event_type for event in recorder.events]
        self.assertFalse(result.success)
        self.assertNotIn("sell.cancel_button", targets)
        self.assertNotIn("sell.min_price_click", targets)
        self.assertNotIn("sell.confirm_button", targets)
        self.assertIn("SELL_WINDOW_OPEN_TIMEOUT_NO_CANCEL", event_types)

    def test_post_submit_verification_mismatch_does_not_retry_submit(self) -> None:
        row = LiveOrderRowRead(raw_text="3 300M", price_base_value=300_000, quantity=3)
        workflow, recorder, _, order_reader = _build(
            "execute",
            [_price("283M", 283_000), _price("300M", 300_000), _price("300M", 300_000)],
            rows=[row],
        )
        result = workflow.run()
        targets = [event.target_id for event in recorder.events if event.event_type == "CLICK_EXECUTED"]
        self.assertFalse(result.success)
        self.assertEqual(result.final_state, LiveSellState.VERIFICATION_FAILED)
        self.assertEqual(targets.count("sell.min_price_click"), 1)
        self.assertEqual(targets.count("sell.confirm_button"), 1)
        self.assertEqual(len(order_reader.calls), 1)

    def test_price_read_journal_records_reads_failures_and_summary(self) -> None:
        log_path = Path("exports/logs/unit_sell_monitor_price_reads.log")
        actual_path: Path | None = None
        clock = _Clock()
        try:
            journal = SellPriceReadJournal(
                run_id="sell-test",
                mode="monitor-test",
                favorite_row="favorite.player_row_03",
                workflow_started_at=clock.now(),
                clock=clock.now,
                monotonic=clock.monotonic,
                log_path=log_path,
                include_failed_price_reads=True,
            )
            actual_path = journal.actual_log_path
            workflow, _, _, _ = _build(
                "monitor-test",
                [_price("283M", 283_000), None, _price("283M", 283_000), _price("300M", 300_000)],
                price_journal=journal,
            )
            result = workflow.run()
            record_types = [record.record_type for record in journal.records]
            summary = journal.summary.to_dict() if journal.summary else {}

            self.assertTrue(result.success)
            self.assertIn("BASELINE", record_types)
            self.assertEqual(record_types.count("CURRENT_MIN_PRICE"), 2)
            self.assertIn("OCR_ATTEMPT_FAILED", record_types)
            self.assertEqual(summary["total_current_price_reads"], 2)
            self.assertEqual(summary["total_failed_ocr_attempts"], 1)
            self.assertTrue(summary["reset_detected"])
            self.assertEqual(result.metadata["price_read_summary"]["last_current_raw"], "300M")
            text = actual_path.read_text(encoding="utf-8") if actual_path else ""
            self.assertIn("LastMinPrice=283M", text)
            self.assertIn("CurrentMinPrice=300M", text)
            self.assertIn("OCR_ATTEMPT_FAILED", text)
            self.assertIn("SUMMARY", text)
        finally:
            if actual_path is not None and actual_path.exists():
                actual_path.unlink()

    def test_price_read_console_output_is_concise(self) -> None:
        clock = _Clock()
        lines: list[str] = []
        journal = SellPriceReadJournal(
            run_id="console-sell",
            mode="monitor-test",
            favorite_row="favorite.player_row_03",
            workflow_started_at=clock.now(),
            clock=clock.now,
            monotonic=clock.monotonic,
            console_output=lines.append,
        )
        baseline = _price("283M", 283_000)
        journal.record_baseline(baseline)
        journal.record_current(
            value=baseline,
            last_value=baseline,
            iteration=1,
            elapsed_monitor_ms=10,
            comparison_result="NO_RESET",
            submission_attempted=False,
            confirmation_click_count=0,
        )
        self.assertEqual(lines[0], "[12:00:00.000] BASELINE - LastMinPrice=283M")
        self.assertEqual(lines[1], "[12:00:00.000] READ #1 - CurrentMinPrice=283M - NO_RESET")

    def test_submit_fast_observability_and_deferred_flush_match_buy_pattern(self) -> None:
        row = LiveOrderRowRead(raw_text="2 300M", price_base_value=300_000, quantity=2)
        workflow, recorder, _, _ = _build(
            "execute",
            [_price("283M", 283_000), _price("300M", 300_000), _price("300M", 300_000)],
            rows=[row],
            submit_fast_path=SubmitFastPathConfig(
                enabled=True,
                after_max_price_click_ms=20,
                force_fast_timing=True,
                defer_noncritical_flush=True,
                precompute_static_prechecks=True,
            ),
        )
        result = workflow.run()
        event_types = [event.event_type for event in recorder.events]
        timing = result.metadata["submit_fast_timing"]

        self.assertTrue(result.success)
        self.assertIn("SUBMIT_FAST_PATH_STARTED", event_types)
        self.assertIn("SUBMIT_FAST_DYNAMIC_PRECHECK_PASSED", event_types)
        self.assertIn("SUBMIT_FAST_CONFIRM_CLICKED", event_types)
        self.assertIn("SUBMIT_FAST_DEFERRED_FLUSH_COMPLETED", event_types)
        self.assertIn("SUBMIT_FAST_TIMING_SUMMARY", event_types)
        self.assertEqual(timing["SubmitFastAfterMinPriceClickMs"], 20)
        self.assertIsNotNone(timing["MsResetDetectedToSubmitFastMinPriceClickExecuted"])
        self.assertIsNotNone(timing["MsSubmitFastMinPriceClickToWaitCompleted"])
        self.assertIsNotNone(timing["MsSubmitFastWaitCompletedToDynamicPrecheckStarted"])
        self.assertIsNotNone(timing["MsSubmitFastSubmissionIntentDuration"])
        self.assertIsNotNone(timing["MsSubmitFastConfirmClickDuration"])
        self.assertIsNotNone(timing["MsSubmitFastMinPriceClickToConfirmClicked"])
        self.assertIsNone(timing["MsSubmitFastPreConfirmFlushDuration"])
        self.assertEqual(result.submission_guard["confirmation_click_count"], 1)

    def test_adaptive_pacing_counters_are_exposed_without_changing_click_guards(self) -> None:
        workflow, recorder, _, _ = _build(
            "monitor-test",
            [_price("283M", 283_000), _price("283M", 283_000), _price("300M", 300_000)],
            adaptive_pacing=AdaptivePacingConfig(
                enabled=True,
                fast_iterations=1,
                slow_iterations=1,
                slowdown_percent=250,
            ),
        )
        result = workflow.run()
        pacing = result.metadata["adaptive_pacing"]
        self.assertEqual(pacing["fast_iteration_count"], 1)
        self.assertEqual(pacing["slow_iteration_count"], 1)
        self.assertTrue(any(event.event_type == "ADAPTIVE_PACING_SLOW_STARTED" for event in recorder.events))
        self.assertEqual(result.submission_guard["confirmation_click_count"], 0)

    def test_invalid_state_transition_is_rejected(self) -> None:
        workflow, _, _, _ = _build("monitor-test", [_price("283M", 283_000)])
        with self.assertRaisesRegex(LiveBuyWorkflowError, "Invalid live SELL state transition"):
            workflow._set_state(LiveSellState.SUBMITTING_SELL_ONCE)


if __name__ == "__main__":
    unittest.main()
