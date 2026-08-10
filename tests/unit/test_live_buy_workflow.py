from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import unittest

from fc_auto.automation.action_executor import ActionExecutor
from fc_auto.automation.keyboard_controller import KeyboardController
from fc_auto.automation.mouse_controller import MouseController
from fc_auto.automation.real_mouse_backend import WindowsMouseBackend
from fc_auto.automation.safety_controller import SafetyController
from fc_auto.domain.enums import LogLevel
from fc_auto.safety.safety_policy import SafetyMode, SafetyPolicy
from fc_auto.window.dpi_awareness import DpiAwarenessService
from fc_auto.window.fixed_coordinate_profile import FixedCoordinateProfile
from fc_auto.window.game_window import GameClientBounds, GameWindowCandidate, GameWindowRect
from fc_auto.workflow.buy_state_verifier import BuyStateVerifier
from fc_auto.workflow.buy_price_read_journal import (
    BuyPriceReadJournal,
    resolve_price_read_log_path,
)
from fc_auto.workflow.digit_template_shadow import DigitTemplateShadowConfig, DigitTemplateShadowRead
from fc_auto.workflow.live_buy_models import (
    AdaptivePacingConfig,
    BuySubmissionGuard,
    LiveBuyConfig,
    LiveBuyEvent,
    LiveBuyMode,
    LiveBuySchedule,
    LiveBuyState,
    LiveBuyTiming,
    LiveBuyWorkflowError,
    LiveOrderRowRead,
    LivePriceRead,
    ResetPriceSelectionGuard,
    SubmitFastPathConfig,
    TimeoutRecoveryConfig,
)
from fc_auto.workflow.live_buy_workflow import LiveBuyEventRecorder, LiveBuyWorkflow


ROOT = Path(__file__).resolve().parents[2]
PROFILE_PATH = ROOT / "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json"


def candidate(
    *,
    hwnd: int = 100,
    origin_x: int = 7,
    origin_y: int = 30,
    width: int = 1920,
    height: int = 1080,
    minimized: bool = False,
    visible: bool = True,
) -> GameWindowCandidate:
    return GameWindowCandidate(
        hwnd=hwnd,
        title="FC ONLINE",
        class_name="FIFAKC",
        process_id=10,
        process_name="fczf.exe",
        window_rect=GameWindowRect(0, 0, width + 15, height + 37),
        client_bounds=GameClientBounds(
            rect=GameWindowRect(0, 0, width, height),
            origin_x=origin_x,
            origin_y=origin_y,
        ),
        visible=visible,
        minimized=minimized,
    )


class MutableWindowProvider:
    def __init__(self, windows: list[GameWindowCandidate]) -> None:
        self.windows = windows

    def enumerate_windows(self, *, include_hidden: bool = False):
        if include_hidden:
            return tuple(self.windows)
        return tuple(item for item in self.windows if item.visible)

    def get_window(self, hwnd: int):
        return next((item for item in self.windows if item.hwnd == hwnd), None)

    def move_resize_window(self, hwnd: int, left: int, top: int, width: int, height: int):
        return False


class SequencedWindowProvider(MutableWindowProvider):
    def __init__(self, sequences: list[list[GameWindowCandidate]]) -> None:
        super().__init__(sequences[0])
        self.sequences = sequences
        self.index = 0

    def enumerate_windows(self, *, include_hidden: bool = False):
        windows = self.sequences[min(self.index, len(self.sequences) - 1)]
        self.index += 1
        if include_hidden:
            return tuple(windows)
        return tuple(item for item in windows if item.visible)

    def get_window(self, hwnd: int):
        windows = self.sequences[min(max(self.index - 1, 0), len(self.sequences) - 1)]
        return next((item for item in windows if item.hwnd == hwnd), None)


class ForegroundSequence:
    def __init__(self, values: list[int]) -> None:
        self.values = list(values)
        self.calls: list[int] = []

    def __call__(self) -> int:
        value = self.values.pop(0) if self.values else self.calls[-1] if self.calls else 0
        self.calls.append(value)
        return value


class AlwaysReady:
    def favorite_page_ready(self, snapshot) -> bool:
        return True

    def confirm_button_ready(self, snapshot) -> bool:
        return True


class VirtualClock:
    def __init__(self) -> None:
        self.base = datetime(2026, 7, 13, 13, 59, tzinfo=timezone.utc)
        self.elapsed = 0.0

    def now(self) -> datetime:
        from datetime import timedelta

        return self.base + timedelta(seconds=self.elapsed)

    def monotonic(self) -> float:
        return self.elapsed

    def sleep(self, seconds: float) -> None:
        self.elapsed += seconds


class FakeMouseBackend:
    def __init__(self) -> None:
        self.clicks: list[tuple[int, int, str]] = []

    def move_to(self, x: int, y: int) -> None:
        pass

    def click(self, x: int, y: int, button: str) -> None:
        self.clicks.append((x, y, button))


class FailingMouseBackend(FakeMouseBackend):
    def __init__(self, fail_on_click: int) -> None:
        super().__init__()
        self.fail_on_click = fail_on_click
        self.attempts = 0

    def click(self, x: int, y: int, button: str) -> None:
        self.attempts += 1
        if self.attempts == self.fail_on_click:
            raise RuntimeError("injected click failure")
        super().click(x, y, button)


class SequencedReadiness:
    def __init__(self, favorite_values: list[bool]) -> None:
        self.favorite_values = list(favorite_values)
        self.confirm_calls = 0

    def favorite_page_ready(self, snapshot) -> bool:
        return self.favorite_values.pop(0) if self.favorite_values else False

    def confirm_button_ready(self, snapshot) -> bool:
        self.confirm_calls += 1
        return True


class ConfirmNotReady(AlwaysReady):
    def __init__(self) -> None:
        self.confirm_calls = 0

    def confirm_button_ready(self, snapshot) -> bool:
        self.confirm_calls += 1
        return False


class FakeUser32:
    def __init__(self) -> None:
        self.positions: list[tuple[int, int]] = []
        self.events: list[int] = []

    def SetCursorPos(self, x: int, y: int) -> int:
        self.positions.append((x, y))
        return 1

    def mouse_event(self, flag: int, dx: int, dy: int, data: int, extra: int) -> None:
        self.events.append(flag)


class FakeStructuredLogger:
    def __init__(self) -> None:
        self.records: list[dict[str, object]] = []

    def log_event(self, **kwargs) -> None:
        self.records.append(kwargs)


class SequenceOcrReader:
    def __init__(
        self,
        max_prices: list[LivePriceRead],
        *,
        input_prices: list[LivePriceRead | None],
        order_rows: list[LiveOrderRowRead | None],
    ) -> None:
        self.max_prices = list(max_prices)
        self.input_prices = list(input_prices)
        self.order_rows = list(order_rows)
        self.calls: list[dict[str, object]] = []

    def read_price(self, target_id: str, *, preprocessing_mode: str, robust_fallback: bool):
        self.calls.append(
            {
                "target": target_id,
                "preprocess": preprocessing_mode,
                "robust": robust_fallback,
            }
        )
        values = self.max_prices if target_id == "buy.max_price" else self.input_prices
        return values.pop(0) if values else None

    def read_order_row(
        self,
        *,
        preprocessing_mode: str,
        robust_fallback: bool,
        use_split_row_fallback: bool,
    ):
        self.calls.append(
            {
                "target": "buy.order_table_last_row",
                "preprocess": preprocessing_mode,
                "robust": robust_fallback,
                "split": use_split_row_fallback,
            }
        )
        return self.order_rows.pop(0) if self.order_rows else None


def price(
    raw: str,
    value: int,
    *,
    target: str = "buy.max_price",
    parsed_type: str = "price_b_suffix",
    metadata: dict[str, object] | None = None,
):
    return LivePriceRead(
        target_id=target,
        raw_text=raw,
        base_value=value,
        parsed_type=parsed_type,
        b_value=value // 1_000_000_000 if parsed_type == "price_b_suffix" else None,
        metadata=metadata or {},
    )


def build_workflow(
    reader: SequenceOcrReader,
    *,
    threshold: int = 5,
    real_actions: bool = True,
    provider: MutableWindowProvider | None = None,
    mode: str = "execute",
    mouse_backend: FakeMouseBackend | None = None,
    readiness: object | None = None,
    max_iterations: int = 10,
    foreground_reader: object | None = None,
    foreground_timeout_ms: int = 1000,
    foreground_poll_ms: int = 20,
    foreground_stable_ms: int = 20,
    price_journal: BuyPriceReadJournal | None = None,
    ocr_retry_limit: int = 1,
    digit_template_shadow: object | None = None,
    digit_template_decision_reader: object | None = None,
    max_price_ocr_source: str = "engine",
    reset_window_start: str | None = None,
    reset_window_end: str | None = None,
    favorite_page_ready_policy: str = "verify",
    max_monitor_seconds: int = 10,
    trusted_max_price_click_token: str | None = "TRUST_BUY_MAX_PRICE_CLICK",
    reset_ratio_min: float | None = 0.5,
    reset_ratio_max: float | None = 1.5,
    timeout_recovery_policy: str = "abort",
    timeout_recovery_max_attempts: int = 20,
    timeout_recovery_anchor_row_index: int = 1,
    timeout_recovery_anchor_row_delay_ms: int = 10,
    timeout_recovery_target_row_delay_ms: int | None = None,
    row_reload_on_reset_candidate_rejected: bool = False,
    adaptive_pacing_enabled: bool = False,
    adaptive_pacing_fast_iterations: int = 50,
    adaptive_pacing_slow_iterations: int = 10,
    adaptive_pacing_slowdown_percent: int = 300,
    adaptive_pacing_include_row_select: bool = False,
    submit_fast_path: bool = False,
    submit_fast_after_max_price_click_ms: int | None = None,
    submit_fast_force_fast_timing: bool | None = None,
    submit_fast_defer_noncritical_flush: bool | None = None,
    submit_fast_precompute_static_prechecks: bool | None = None,
    submit_fast_skip_confirm_button_ready: bool = False,
    allow_submit_fast_readiness_skip_under_50ms: bool = False,
    digit_template_confidence_thresholds: dict[str, float] | None = None,
    digit_template_confidence_threshold_sources: dict[str, str] | None = None,
):
    profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)
    window_provider = provider or MutableWindowProvider([candidate()])
    verifier = BuyStateVerifier(
        profile=profile,
        window_provider=window_provider,
        foreground_hwnd_reader=foreground_reader or (lambda: 100),
        dpi_awareness_service=DpiAwarenessService(dpi_reader=lambda hwnd: 96),
        readiness_provider=readiness or AlwaysReady(),
    )
    safety = SafetyController(max_retry=1000)
    safety.mark_running()
    mouse_backend = mouse_backend or FakeMouseBackend()
    executor = ActionExecutor(
        mouse_controller=MouseController(
            backend=mouse_backend if real_actions else None,
            dry_run=not real_actions,
        ),
        keyboard_controller=KeyboardController(dry_run=True),
        safety_controller=safety,
        safety_policy=SafetyPolicy(
            mode=SafetyMode.PRODUCTION if real_actions else SafetyMode.MOCK_DRY_RUN,
            production_enabled=real_actions,
            allowed_action_types=("click",),
        ),
        require_safety_decisions=True,
    )
    clock = VirtualClock()
    config = LiveBuyConfig(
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
            favorite_page_timeout_ms=100,
            ocr_retry_delay_ms=10,
            loop_delay_ms=10,
            max_monitor_seconds=max_monitor_seconds,
            max_iterations=max_iterations,
            foreground_acquire_timeout_ms=foreground_timeout_ms,
            foreground_poll_ms=foreground_poll_ms,
            foreground_stable_ms=foreground_stable_ms,
            timeout_recovery_anchor_row_delay_ms=timeout_recovery_anchor_row_delay_ms,
            timeout_recovery_target_row_delay_ms=timeout_recovery_target_row_delay_ms,
        ),
        success_quantity_less_than=threshold,
        ocr_retry_limit=ocr_retry_limit,
        enable_real_actions=real_actions,
        allow_submit_buy=real_actions and mode == "execute",
        confirm_submit_token=(
            "CONFIRM_SINGLE_BUY" if real_actions and mode == "execute" else None
        ),
        trusted_max_price_click_token=(
            trusted_max_price_click_token if mode == "execute" else None
        ),
        interactive_arm_confirmed=real_actions,
        digit_template_shadow_enabled=digit_template_shadow is not None,
        max_price_ocr_source=max_price_ocr_source,
        digit_template_confidence_thresholds=digit_template_confidence_thresholds or {},
        digit_template_confidence_threshold_sources=digit_template_confidence_threshold_sources or {},
        reset_ratio_min=reset_ratio_min if mode == "execute" else None,
        reset_ratio_max=reset_ratio_max if mode == "execute" else None,
        reset_window_start=reset_window_start,
        reset_window_end=reset_window_end,
        favorite_page_ready_policy=favorite_page_ready_policy,
        timeout_recovery=TimeoutRecoveryConfig(
            policy=timeout_recovery_policy,
            anchor_row_index=timeout_recovery_anchor_row_index,
            max_attempts=timeout_recovery_max_attempts,
            row_reload_on_reset_candidate_rejected=row_reload_on_reset_candidate_rejected,
        ),
        adaptive_pacing=AdaptivePacingConfig(
            enabled=adaptive_pacing_enabled,
            fast_iterations=adaptive_pacing_fast_iterations,
            slow_iterations=adaptive_pacing_slow_iterations,
            slowdown_percent=adaptive_pacing_slowdown_percent,
            include_row_select=adaptive_pacing_include_row_select,
        ),
        submit_fast_path=SubmitFastPathConfig(
            enabled=submit_fast_path,
            after_max_price_click_ms=submit_fast_after_max_price_click_ms,
            force_fast_timing=submit_fast_force_fast_timing,
            defer_noncritical_flush=submit_fast_defer_noncritical_flush,
            precompute_static_prechecks=submit_fast_precompute_static_prechecks,
            skip_confirm_button_ready=submit_fast_skip_confirm_button_ready,
            allow_readiness_skip_under_50ms=allow_submit_fast_readiness_skip_under_50ms,
        ),
    )
    workflow = LiveBuyWorkflow(
        config=config,
        verifier=verifier,
        ocr_reader=reader,
        action_executor=executor,
        recorder=LiveBuyEventRecorder(),
        clock=clock.now,
        monotonic=clock.monotonic,
        sleeper=clock.sleep,
        run_id="run-1",
        price_journal=price_journal,
        digit_template_shadow=digit_template_shadow,  # type: ignore[arg-type]
        digit_template_decision_reader=digit_template_decision_reader,  # type: ignore[arg-type]
    )
    return workflow, mouse_backend, window_provider


class FakeDigitTemplateShadow:
    enabled = True
    actual_log_path = None
    config = DigitTemplateShadowConfig(enabled=True)

    def __init__(self, *, template_base_value: int = 18_900_000_000_000) -> None:
        self.template_base_value = template_base_value
        self.calls: list[dict[str, object]] = []
        self.closed = False

    def record_read(self, value: LivePriceRead, *, iteration: int, phase: str, fresh_capture_timestamp: str):
        self.calls.append(
            {
                "source": value.raw_text,
                "iteration": iteration,
                "phase": phase,
                "fresh_capture_timestamp": fresh_capture_timestamp,
            }
        )
        agreement = value.base_value == self.template_base_value
        conflict = not agreement
        return DigitTemplateShadowRead(
            target_id=value.target_id,
            run_id="run-1",
            iteration=iteration,
            phase=phase,
            timestamp=datetime(2026, 7, 13, tzinfo=timezone.utc),
            monotonic_timestamp=1.0,
            source_ocr_text=value.raw_text,
            source_ocr_base_value=value.base_value,
            source_ocr_valid=True,
            digit_template_text="18,900B",
            digit_template_base_value=self.template_base_value,
            digit_template_valid=True,
            digit_template_failure_reason=None,
            digit_template_confidence=0.95,
            digit_template_latency_ms=1.0,
            agreement=agreement,
            conflict=conflict,
            no_read=False,
            fresh_capture_timestamp=fresh_capture_timestamp,
        )

    def close(self) -> None:
        self.closed = True


class FakeDigitTemplateDecisionReader:
    def __init__(self, values: list[LivePriceRead | None]) -> None:
        self.values = list(values)
        self.calls: list[dict[str, object]] = []

    def read_price(
        self,
        *,
        iteration: int,
        phase: str,
        fresh_capture_timestamp: str,
        preprocessing_mode: str,
        robust_fallback: bool,
    ):
        self.calls.append(
            {
                "iteration": iteration,
                "phase": phase,
                "fresh_capture_timestamp": fresh_capture_timestamp,
                "preprocess": preprocessing_mode,
                "robust": robust_fallback,
            }
        )
        value = self.values.pop(0) if self.values else None
        read = DigitTemplateShadowRead(
            target_id="buy.max_price",
            run_id="run-1",
            iteration=iteration,
            phase=phase,
            timestamp=datetime(2026, 7, 13, tzinfo=timezone.utc),
            monotonic_timestamp=1.0,
            source_ocr_text=None,
            source_ocr_base_value=None,
            source_ocr_valid=False,
            digit_template_text=value.raw_text if value is not None else "",
            digit_template_base_value=value.base_value if value is not None else None,
            digit_template_valid=value is not None,
            digit_template_failure_reason=None if value is not None else "no_foreground",
            digit_template_confidence=value.confidence if value is not None else 0.0,
            digit_template_latency_ms=1.0,
            agreement=False,
            conflict=False,
            no_read=value is None,
            fresh_capture_timestamp=fresh_capture_timestamp,
        )
        if value is not None and value.metadata.get("max_price_ocr_source") != "digit-template":
            value = price(
                value.raw_text,
                value.base_value,
                metadata={
                    "max_price_ocr_source": "digit-template",
                    "decision_text": value.raw_text,
                    "decision_base_value": value.base_value,
                    "decision_valid": True,
                    "digit_template_text": value.raw_text,
                    "digit_template_base_value": value.base_value,
                    "digit_template_valid": True,
                    "digit_template_confidence": value.confidence,
                },
            )
        return value, read


class LiveBuyModelsTests(unittest.TestCase):
    def test_required_states_exist(self) -> None:
        self.assertEqual(LiveBuyState.WAITING_FOR_START.value, "WAITING_FOR_START")
        self.assertEqual(
            LiveBuyState.WAITING_FOR_GAME_FOREGROUND.value,
            "WAITING_FOR_GAME_FOREGROUND",
        )
        self.assertEqual(LiveBuyState.GAME_FOREGROUND_ACQUIRED.value, "GAME_FOREGROUND_ACQUIRED")
        self.assertEqual(LiveBuyState.WAITING_FOR_PLAYER_SELECTION.value, "WAITING_FOR_PLAYER_SELECTION")
        self.assertEqual(LiveBuyState.WAITING_FOR_BUY_WINDOW.value, "WAITING_FOR_BUY_WINDOW")
        self.assertEqual(LiveBuyState.MONITOR_TEST_COMPLETED.value, "MONITOR_TEST_COMPLETED")
        self.assertEqual(LiveBuyState.WAITING_FOR_PRICE_INPUT.value, "WAITING_FOR_PRICE_INPUT")
        self.assertEqual(LiveBuyState.RESET_PRICE_TEST_COMPLETED.value, "RESET_PRICE_TEST_COMPLETED")
        self.assertEqual(LiveBuyState.SUBMITTED_NOT_VERIFIED.value, "SUBMITTED_NOT_VERIFIED")
        self.assertEqual(LiveBuyState.STOPPED.value, "STOPPED")

    def test_row_three_resolves_semantic_target(self) -> None:
        config = LiveBuyConfig(
            mode="click-smoke-test",
            favorite_row_index=3,
            schedule=LiveBuySchedule(start_now=True),
        )
        self.assertEqual(config.row_target_id, "favorite.player_row_03")

    def test_schedule_rejects_ambiguous_time(self) -> None:
        schedule = LiveBuySchedule(reset_at="14:00", start_before_seconds=60)
        with self.assertRaisesRegex(LiveBuyWorkflowError, "HH:MM:SS"):
            schedule.resolve(datetime(2026, 7, 13, 13, 0, tzinfo=timezone.utc))

    def test_late_start_fails_closed(self) -> None:
        now = datetime(2026, 7, 13, 14, 0, 11, tzinfo=timezone.utc)
        schedule = LiveBuySchedule(reset_at="14:00:00", late_start_grace_seconds=10)
        reset, _ = schedule.resolve(now)
        self.assertTrue(schedule.is_too_late(now, reset))

    def test_minimum_settle_delay_is_enforced(self) -> None:
        with self.assertRaisesRegex(LiveBuyWorkflowError, "after_open_click_ms"):
            LiveBuyTiming(after_open_click_ms=9)

    def test_foreground_timing_validation(self) -> None:
        with self.assertRaisesRegex(LiveBuyWorkflowError, "foreground_poll_ms"):
            LiveBuyTiming(foreground_poll_ms=19)
        with self.assertRaisesRegex(LiveBuyWorkflowError, "foreground_stable_ms"):
            LiveBuyTiming(foreground_poll_ms=50, foreground_stable_ms=40)
        with self.assertRaisesRegex(LiveBuyWorkflowError, "foreground_stable_ms"):
            LiveBuyTiming(foreground_acquire_timeout_ms=50, foreground_poll_ms=20, foreground_stable_ms=60)

    def test_conservative_live_buy_timing_defaults(self) -> None:
        timing = LiveBuyTiming()
        self.assertEqual(timing.after_row_select_ms, 1000)
        self.assertEqual(timing.after_open_click_ms, 700)
        self.assertEqual(timing.buy_window_open_timeout_ms, 4000)
        self.assertEqual(timing.ocr_retry_delay_ms, 150)
        self.assertEqual(timing.after_max_price_click_ms, 150)
        self.assertEqual(timing.price_input_verify_timeout_ms, 2500)
        self.assertEqual(timing.price_input_poll_ms, 100)
        self.assertEqual(timing.price_input_stable_reads, 1)

    def test_loop_delay_can_be_zero_for_monitor_limits(self) -> None:
        timing = LiveBuyTiming(loop_delay_ms=0)
        self.assertEqual(timing.loop_delay_ms, 0)

    def test_reset_window_allows_unlimited_zero_monitor_caps(self) -> None:
        config = LiveBuyConfig(
            mode="monitor-test",
            favorite_row_index=3,
            schedule=LiveBuySchedule(start_now=True),
            timing=LiveBuyTiming(max_iterations=0, max_monitor_seconds=0),
            enable_real_actions=True,
            interactive_arm_confirmed=True,
            reset_window_start="13:55",
            reset_window_end="14:15",
        )
        self.assertTrue(config.reset_window_enabled)
        self.assertEqual(config.timing.max_iterations, 0)
        self.assertEqual(config.timing.max_monitor_seconds, 0)
        self.assertEqual(config.reset_window_start, "13:55:00")
        self.assertEqual(config.reset_window_end, "14:15:00")
        self.assertEqual(config.reset_window_start_seconds, 13 * 3600 + 55 * 60)
        self.assertEqual(config.reset_window_end_seconds, 14 * 3600 + 15 * 60)
        self.assertFalse(config.to_dict()["iteration_cap_enabled"])
        self.assertFalse(config.to_dict()["monitor_seconds_cap_enabled"])

    def test_reset_window_hhmmss_parses_and_normalizes(self) -> None:
        config = LiveBuyConfig(
            mode="monitor-test",
            favorite_row_index=3,
            schedule=LiveBuySchedule(start_now=True),
            timing=LiveBuyTiming(max_iterations=0, max_monitor_seconds=0),
            enable_real_actions=True,
            interactive_arm_confirmed=True,
            reset_window_start="03:55:30",
            reset_window_end="04:15:05",
        )
        self.assertEqual(config.reset_window_start, "03:55:30")
        self.assertEqual(config.reset_window_end, "04:15:05")
        self.assertEqual(config.reset_window_start_seconds, 3 * 3600 + 55 * 60 + 30)
        self.assertEqual(config.reset_window_end_seconds, 4 * 3600 + 15 * 60 + 5)

    def test_reset_window_boundary_times_parse(self) -> None:
        config = LiveBuyConfig(
            mode="monitor-test",
            favorite_row_index=3,
            schedule=LiveBuySchedule(start_now=True),
            timing=LiveBuyTiming(max_iterations=0, max_monitor_seconds=0),
            enable_real_actions=True,
            interactive_arm_confirmed=True,
            reset_window_start="00:00:00",
            reset_window_end="23:59:59",
        )
        self.assertEqual(config.reset_window_start_seconds, 0)
        self.assertEqual(config.reset_window_end_seconds, 86_399)

    def test_reset_window_invalid_clock_times_fail_clearly(self) -> None:
        for value in ("24:00:00", "03:60:00", "03:55:99", "abc", "3:5"):
            with self.subTest(value=value):
                with self.assertRaises(LiveBuyWorkflowError):
                    LiveBuyConfig(
                        mode="monitor-test",
                        favorite_row_index=3,
                        schedule=LiveBuySchedule(start_now=True),
                        timing=LiveBuyTiming(max_iterations=0, max_monitor_seconds=0),
                        enable_real_actions=True,
                        interactive_arm_confirmed=True,
                        reset_window_start=value,
                        reset_window_end="04:15:00",
                    )

    def test_zero_monitor_caps_without_reset_window_fail_closed(self) -> None:
        with self.assertRaisesRegex(LiveBuyWorkflowError, "max_iterations"):
            LiveBuyConfig(
                mode="monitor-test",
                favorite_row_index=3,
                schedule=LiveBuySchedule(start_now=True),
                timing=LiveBuyTiming(max_iterations=0, max_monitor_seconds=0),
                enable_real_actions=True,
                interactive_arm_confirmed=True,
            )

    def test_reset_window_rejects_partial_and_allows_guarded_execute_config(self) -> None:
        with self.assertRaisesRegex(LiveBuyWorkflowError, "supplied together"):
            LiveBuyConfig(
                mode="monitor-test",
                favorite_row_index=3,
                schedule=LiveBuySchedule(start_now=True),
                enable_real_actions=True,
                interactive_arm_confirmed=True,
                reset_window_start="13:55",
            )
        config = LiveBuyConfig(
            mode="execute",
            favorite_row_index=3,
            schedule=LiveBuySchedule(start_now=True),
            enable_real_actions=True,
            allow_submit_buy=True,
            confirm_submit_token="CONFIRM_SINGLE_BUY",
            trusted_max_price_click_token="TRUST_BUY_MAX_PRICE_CLICK",
            interactive_arm_confirmed=True,
            reset_ratio_min=0.5,
            reset_ratio_max=1.5,
            reset_window_start="13:55",
            reset_window_end="14:15",
        )
        self.assertTrue(config.reset_window_enabled)
        self.assertEqual(config.reset_window_start, "13:55:00")

    def test_monitor_test_submit_permission_is_always_false(self) -> None:
        config = LiveBuyConfig(
            mode="monitor-test",
            favorite_row_index=3,
            schedule=LiveBuySchedule(start_now=True),
            enable_real_actions=True,
            allow_submit_buy=True,
            confirm_submit_token="CONFIRM_SINGLE_BUY",
            stop_on_reset=True,
            interactive_arm_confirmed=True,
        )
        self.assertFalse(config.submit_permission)
        self.assertTrue(config.to_dict()["stop_on_reset"])

    def test_reset_price_test_submit_permission_is_always_false(self) -> None:
        config = LiveBuyConfig(
            mode="reset-price-test",
            favorite_row_index=3,
            schedule=LiveBuySchedule(start_now=True),
            enable_real_actions=True,
            allow_submit_buy=True,
            confirm_submit_token="CONFIRM_SINGLE_BUY",
            interactive_arm_confirmed=True,
        )
        self.assertFalse(config.submit_permission)

    def test_reset_price_selection_guard_is_stable_and_single_use(self) -> None:
        guard = ResetPriceSelectionGuard("run")
        guard.prepare_selection(target_id="buy.max_price_click", price_base_value=19_800_000_000_000)
        guard.record_selection_clicked(datetime(2026, 7, 13, tzinfo=timezone.utc))
        self.assertEqual(guard.to_dict()["selection_click_count"], 1)
        with self.assertRaisesRegex(LiveBuyWorkflowError, "second"):
            guard.assert_no_second_selection()
        with self.assertRaisesRegex(LiveBuyWorkflowError, "already"):
            guard.prepare_selection(target_id="buy.max_price_click", price_base_value=19_800_000_000_000)

    def test_submission_guard_is_stable_and_single_use(self) -> None:
        guard = BuySubmissionGuard("run", True)
        guard.prepare_confirmation(target_id="buy.confirm_button", price_base_value=19_800_000_000_000)
        guard.record_confirmation_clicked(datetime(2026, 7, 13, tzinfo=timezone.utc))
        self.assertEqual(guard.to_dict()["confirmation_click_count"], 1)
        with self.assertRaisesRegex(LiveBuyWorkflowError, "second"):
            guard.assert_no_second_confirmation()

    def test_foreground_poll_events_log_below_info(self) -> None:
        logger = FakeStructuredLogger()
        recorder = LiveBuyEventRecorder(structured_logger=logger)  # type: ignore[arg-type]
        recorder.record(
            LiveBuyEvent(
                run_id="run",
                timestamp=datetime(2026, 7, 13, tzinfo=timezone.utc),
                monotonic_timestamp=1.0,
                mode="click-smoke-test",
                state=LiveBuyState.WAITING_FOR_GAME_FOREGROUND.value,
                iteration=0,
                event_type="FOREGROUND_POLL",
                message="poll",
            )
        )
        self.assertEqual(logger.records[0]["level"], LogLevel.DEBUG)

    def test_submit_intent_stays_true_if_click_never_records_success(self) -> None:
        guard = BuySubmissionGuard("run", True)
        guard.prepare_confirmation(target_id="buy.confirm_button", price_base_value=1)
        self.assertTrue(guard.submission_attempted)
        self.assertEqual(guard.confirmation_click_count, 0)
        with self.assertRaises(LiveBuyWorkflowError):
            guard.prepare_confirmation(target_id="buy.confirm_button", price_base_value=1)

    def test_real_mouse_backend_uses_one_down_up_pair(self) -> None:
        user32 = FakeUser32()
        backend = WindowsMouseBackend(platform_name="win32", user32_factory=lambda: user32)
        backend.click(100, 200, "left")
        self.assertEqual(user32.positions, [(100, 200)])
        self.assertEqual(user32.events, [0x0002, 0x0004])

    def test_real_mouse_backend_fails_closed_off_windows(self) -> None:
        backend = WindowsMouseBackend(platform_name="linux")
        with self.assertRaisesRegex(Exception, "only on Windows"):
            backend.click(1, 1, "left")


class BuyStateVerifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)

    def verifier(self, provider: MutableWindowProvider, foreground: int = 100) -> BuyStateVerifier:
        return BuyStateVerifier(
            profile=self.profile,
            window_provider=provider,
            foreground_hwnd_reader=lambda: foreground,
            dpi_awareness_service=DpiAwarenessService(dpi_reader=lambda hwnd: 96),
            readiness_provider=AlwaysReady(),
        )

    def test_profile_loaded_row_click_converts_with_current_origin(self) -> None:
        provider = MutableWindowProvider([candidate(origin_x=7, origin_y=30)])
        verifier = self.verifier(provider)
        verifier.arm(favorite_row_target="favorite.player_row_03")
        resolved = verifier.resolve_click("favorite.player_row_03")
        self.assertEqual(resolved.local_point, {"x": 475, "y": 415})
        self.assertEqual(resolved.screen_point, {"x": 482, "y": 445})

    def test_origin_drift_is_re_resolved_before_click(self) -> None:
        provider = MutableWindowProvider([candidate(origin_x=7, origin_y=30)])
        verifier = self.verifier(provider)
        verifier.arm(favorite_row_target="favorite.player_row_03")
        provider.windows = [candidate(origin_x=20, origin_y=40)]
        resolved = verifier.resolve_click("favorite.buy_open_button")
        self.assertEqual(resolved.screen_point, {"x": 1340, "y": 1000})

    def test_focus_loss_blocks_click_resolution(self) -> None:
        verifier = self.verifier(MutableWindowProvider([candidate()]), foreground=999)
        with self.assertRaisesRegex(LiveBuyWorkflowError, "foreground"):
            verifier.arm(favorite_row_target="favorite.player_row_03")

    def test_hwnd_change_blocks_click(self) -> None:
        provider = MutableWindowProvider([candidate()])
        verifier = self.verifier(provider)
        verifier.arm(favorite_row_target="favorite.player_row_03")
        provider.windows = [candidate(hwnd=101)]
        verifier.foreground_hwnd_reader = lambda: 101
        with self.assertRaisesRegex(LiveBuyWorkflowError, "HWND changed"):
            verifier.resolve_click("favorite.buy_open_button")

    def test_minimized_window_blocks_arming(self) -> None:
        verifier = self.verifier(MutableWindowProvider([candidate(minimized=True)]))
        with self.assertRaisesRegex(LiveBuyWorkflowError, "minimized"):
            verifier.arm(favorite_row_target="favorite.player_row_03")

    def test_client_size_drift_blocks_click(self) -> None:
        provider = MutableWindowProvider([candidate()])
        verifier = self.verifier(provider)
        verifier.arm(favorite_row_target="favorite.player_row_03")
        provider.windows = [candidate(width=1800)]
        with self.assertRaises(LiveBuyWorkflowError):
            verifier.resolve_click("favorite.buy_open_button")

    def test_invalid_profile_target_blocks_click(self) -> None:
        verifier = self.verifier(MutableWindowProvider([candidate()]))
        verifier.arm(favorite_row_target="favorite.player_row_03")
        with self.assertRaisesRegex(LiveBuyWorkflowError, "Unknown profile click target"):
            verifier.resolve_click("buy.unknown")


class LiveBuyWorkflowTests(unittest.TestCase):
    def test_digit_template_threshold_event_is_emitted_from_profile_context(self) -> None:
        workflow, _, _ = build_workflow(
            SequenceOcrReader(
                [price("18,900B", 18_900_000_000_000)],
                input_prices=[],
                order_rows=[],
            ),
            mode="click-smoke-test",
            digit_template_confidence_thresholds={"buy.max_price": 0.5},
            digit_template_confidence_threshold_sources={"buy.max_price": "profile_registry"},
        )

        result = workflow.run()

        events = [event for event in result.events if event.event_type == "DIGIT_TEMPLATE_CONFIDENCE_THRESHOLD_SELECTED"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].metadata["target_id"], "buy.max_price")
        self.assertEqual(events[0].metadata["threshold"], 0.5)
        self.assertEqual(events[0].metadata["source"], "profile_registry")

    def success_reader(self, *, quantity: int = 2) -> SequenceOcrReader:
        return SequenceOcrReader(
            [
                price("19,800B", 19_800_000_000_000),
                price("19,800B", 19_800_000_000_000),
                price("20,000B", 20_000_000_000_000),
                price("20,000B", 20_000_000_000_000),
            ],
            input_prices=[
                price(
                    "20,000,000,000,000",
                    20_000_000_000_000,
                    target="buy.price_input",
                    parsed_type="price_full_numeric",
                ),
                price(
                    "20,000,000,000,000",
                    20_000_000_000_000,
                    target="buy.price_input",
                    parsed_type="price_full_numeric",
                ),
            ],
            order_rows=[LiveOrderRowRead("20,000B 2", 20_000_000_000_000, quantity)],
        )

    def test_success_uses_exclusive_default_threshold(self) -> None:
        workflow, mouse, _ = build_workflow(self.success_reader(quantity=4))
        result = workflow.run()
        self.assertTrue(result.success)
        self.assertEqual(result.submission_guard.confirmation_click_count, 1)
        self.assertEqual(len(mouse.clicks), 9)
        event_types = [event.event_type for event in result.events]
        self.assertIn("TRUSTED_MAX_PRICE_CLICK_TOKEN_VERIFIED", event_types)
        self.assertIn("RESET_CANDIDATE_VALIDATED", event_types)
        self.assertIn("SUBMISSION_PRECHECK_PASSED", event_types)
        self.assertIn("SUBMISSION_INTENT_RECORDED", event_types)
        self.assertIn("BUY_CONFIRM_CLICKED", event_types)
        self.assertIn("BUY_SUCCESS", event_types)
        self.assertNotIn("PRICE_INPUT_VERIFIED", event_types)

    def test_click_smoke_stops_after_row_open_read_cancel(self) -> None:
        reader = SequenceOcrReader(
            [price("19,800B", 19_800_000_000_000)],
            input_prices=[],
            order_rows=[],
        )
        workflow, mouse, _ = build_workflow(reader, mode="click-smoke-test")
        result = workflow.run()
        click_order = [
            event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"
        ]
        self.assertEqual(
            click_order,
            ["favorite.player_row_03", "favorite.buy_open_button", "buy.cancel_button"],
        )
        self.assertNotIn("buy.max_price_click", click_order)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertEqual(len(mouse.clicks), 3)

    def test_monitor_test_detects_reset_without_submission_clicks(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(reader, mode="monitor-test", max_iterations=5)
        result = workflow.run()
        click_order = [
            event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"
        ]
        self.assertEqual(
            click_order,
            [
                "favorite.player_row_03",
                "favorite.buy_open_button",
                "buy.cancel_button",
                "favorite.buy_open_button",
                "buy.cancel_button",
                "favorite.buy_open_button",
                "buy.cancel_button",
                "favorite.buy_open_button",
            ],
        )
        self.assertIn("RESET_DETECTED", [event.event_type for event in result.events])
        self.assertNotIn("buy.max_price_click", click_order)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertFalse(result.submission_guard.submission_attempted)
        self.assertEqual(result.submission_guard.confirmation_click_count, 0)

    def test_digit_template_shadow_conflict_does_not_change_monitor_decision(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        shadow = FakeDigitTemplateShadow(template_base_value=18_900_000_000_000)
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=5,
            digit_template_shadow=shadow,
        )
        result = workflow.run()
        event_types = [event.event_type for event in result.events]
        click_order = [
            event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"
        ]

        self.assertEqual(result.stop_reason, "reset_detected_monitor_test")
        self.assertIn("DIGIT_TEMPLATE_SHADOW_STARTED", event_types)
        self.assertIn("DIGIT_TEMPLATE_SHADOW_AGREEMENT", event_types)
        self.assertIn("DIGIT_TEMPLATE_SHADOW_CONFLICT", event_types)
        self.assertIn("RESET_DETECTED", event_types)
        self.assertNotIn("buy.max_price_click", click_order)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertFalse(result.submission_guard.submission_attempted)
        self.assertEqual(result.submission_guard.confirmation_click_count, 0)
        self.assertEqual([call["phase"] for call in shadow.calls], ["baseline", "current"])
        self.assertTrue(shadow.closed)

    def test_monitor_digit_template_source_drives_ready_baseline_and_current(self) -> None:
        source_reader = SequenceOcrReader(
            [
                price("491,000B", 491_000_000_000_000),
                price("999,000B", 999_000_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        digit_reader = FakeDigitTemplateDecisionReader(
            [
                price("451,000B", 451_000_000_000_000),
                price("451,000B", 451_000_000_000_000),
            ]
        )
        workflow, _, _ = build_workflow(
            source_reader,
            mode="monitor-test",
            max_iterations=1,
            max_price_ocr_source="digit-template",
            digit_template_decision_reader=digit_reader,
        )
        result = workflow.run()
        event_types = [event.event_type for event in result.events]

        self.assertEqual(result.last_max_price.raw_text, "451,000B")
        self.assertEqual(result.current_max_price.raw_text, "451,000B")
        self.assertIn("DIGIT_TEMPLATE_DECISION_READ", event_types)
        self.assertIn("MAX_PRICE_DECISION_READ_ACCEPTED", event_types)
        self.assertIn("SOURCE_OCR_IGNORED_FOR_MAX_PRICE", event_types)
        self.assertIn("NO_RESET", event_types)
        self.assertNotIn("RESET_DETECTED", event_types)
        self.assertEqual([call["target"] for call in source_reader.calls if call["target"] == "buy.max_price"], [])
        self.assertEqual([call["phase"] for call in digit_reader.calls], ["baseline", "current"])

    def test_reset_price_digit_template_source_ignores_false_source_reset_value(self) -> None:
        source_reader = SequenceOcrReader(
            [price("491,000B", 491_000_000_000_000)],
            input_prices=[
                price(
                    "452,000,000,000,000",
                    452_000_000_000_000,
                    target="buy.price_input",
                    parsed_type="price_full_numeric",
                )
            ],
            order_rows=[],
        )
        digit_reader = FakeDigitTemplateDecisionReader(
            [
                price("451,000B", 451_000_000_000_000),
                price("451,000B", 451_000_000_000_000),
                price("452,000B", 452_000_000_000_000),
            ]
        )
        workflow, _, _ = build_workflow(
            source_reader,
            mode="reset-price-test",
            max_iterations=3,
            max_price_ocr_source="digit-template",
            digit_template_decision_reader=digit_reader,
        )
        result = workflow.run()
        click_order = [
            event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"
        ]

        self.assertIn("RESET_DETECTED", [event.event_type for event in result.events])
        self.assertEqual(result.current_max_price.raw_text, "452,000B")
        self.assertEqual(click_order.count("buy.max_price_click"), 1)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertEqual([call["target"] for call in source_reader.calls if call["target"] == "buy.max_price"], [])

    def test_digit_template_no_read_retries_without_source_fallback_or_submit_clicks(self) -> None:
        source_reader = SequenceOcrReader(
            [price("451,000B", 451_000_000_000_000), price("452,000B", 452_000_000_000_000)],
            input_prices=[],
            order_rows=[],
        )
        digit_reader = FakeDigitTemplateDecisionReader([None, None])
        workflow, _, _ = build_workflow(
            source_reader,
            mode="monitor-test",
            max_iterations=1,
            ocr_retry_limit=1,
            max_price_ocr_source="digit-template",
            digit_template_decision_reader=digit_reader,
        )
        result = workflow.run()
        click_order = [
            event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"
        ]
        event_types = [event.event_type for event in result.events]

        self.assertFalse(result.success)
        self.assertIn("DIGIT_TEMPLATE_DECISION_NO_READ", event_types)
        self.assertNotIn("buy.max_price_click", click_order)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertEqual([call["target"] for call in source_reader.calls if call["target"] == "buy.max_price"], [])
        self.assertEqual(len(digit_reader.calls), 2)

    def test_monitor_test_max_iterations_stops_without_submission(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(reader, mode="monitor-test", max_iterations=2)
        result = workflow.run()
        self.assertEqual(result.stop_reason, "max_iterations")
        self.assertFalse(result.submission_guard.submission_attempted)
        self.assertEqual(result.submission_guard.confirmation_click_count, 0)

    def test_reset_window_before_start_waits_before_first_click(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=0,
            max_monitor_seconds=0,
            reset_window_start="14:00",
            reset_window_end="14:05",
        )
        result = workflow.run()
        event_types = [event.event_type for event in result.events]
        row_click = next(
            event for event in result.events if event.event_type == "CLICK_EXECUTED" and event.target_id == "favorite.player_row_03"
        )
        self.assertIn("WAITING_FOR_RESET_WINDOW_START", event_types)
        self.assertIn("RESET_WINDOW_STARTED", event_types)
        self.assertGreaterEqual(row_click.timestamp.hour * 60 + row_click.timestamp.minute, 14 * 60)
        self.assertEqual(result.stop_reason, "reset_detected_monitor_test")

    def test_reset_window_after_end_stops_before_clicks(self) -> None:
        reader = SequenceOcrReader([], input_prices=[], order_rows=[])
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=0,
            max_monitor_seconds=0,
            reset_window_start="13:00",
            reset_window_end="13:30",
        )
        result = workflow.run()
        click_order = [event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"]
        self.assertEqual(click_order, [])
        self.assertEqual(result.stop_reason, "reset_window_expired")
        self.assertIn("RESET_WINDOW_EXPIRED", [event.event_type for event in result.events])

    def test_cross_midnight_reset_window_starts_when_inside_window(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=0,
            max_monitor_seconds=0,
            reset_window_start="13:55",
            reset_window_end="00:15",
        )
        result = workflow.run()
        self.assertIn("RESET_WINDOW_STARTED", [event.event_type for event in result.events])
        self.assertEqual(result.stop_reason, "reset_detected_monitor_test")

    def test_reset_window_mode_zero_caps_do_not_stop_by_iteration_or_seconds(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=0,
            max_monitor_seconds=0,
            reset_window_start="13:55",
            reset_window_end="14:15",
        )
        result = workflow.run()
        self.assertEqual(result.iterations, 3)
        self.assertEqual(result.stop_reason, "reset_detected_monitor_test")
        self.assertNotIn("MAX_ITERATIONS_REACHED", [event.event_type for event in result.events])
        self.assertNotIn("MONITOR_TIMEOUT", [event.event_type for event in result.events])

    def test_reset_window_zero_caps_stop_by_window_expiry(self) -> None:
        reader = SequenceOcrReader(
            [price("18,900B", 18_900_000_000_000)]
            + [None for _ in range(40)],  # type: ignore[list-item]
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=0,
            max_monitor_seconds=0,
            ocr_retry_limit=1,
            reset_window_start="13:55:00",
            reset_window_end="13:59:01",
            favorite_page_ready_policy="delay-only",
            timeout_recovery_policy="favorite-row-reload",
        )
        result = workflow.run()
        self.assertEqual(result.stop_reason, "reset_window_expired")
        self.assertIn("RESET_WINDOW_EXPIRED", [event.event_type for event in result.events])
        self.assertNotIn("MAX_ITERATIONS_REACHED", [event.event_type for event in result.events])
        self.assertNotIn("MONITOR_TIMEOUT", [event.event_type for event in result.events])

    def test_reset_window_positive_iteration_cap_remains_safety_cap(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=1,
            max_monitor_seconds=0,
            reset_window_start="13:55",
            reset_window_end="14:15",
        )
        result = workflow.run()
        self.assertEqual(result.stop_reason, "max_iterations")
        self.assertIn("MAX_ITERATIONS_REACHED", [event.event_type for event in result.events])

    def test_reset_window_positive_seconds_cap_remains_safety_cap(self) -> None:
        reader = SequenceOcrReader(
            [price("18,900B", 18_900_000_000_000)]
            + [price("18,900B", 18_900_000_000_000) for _ in range(40)],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=0,
            max_monitor_seconds=1,
            reset_window_start="13:55",
            reset_window_end="14:15",
        )
        result = workflow.run()
        self.assertEqual(result.stop_reason, "max_monitor_timeout")
        self.assertIn("MONITOR_TIMEOUT", [event.event_type for event in result.events])

    def test_delay_only_policy_skips_favorite_page_verification_between_reopens(self) -> None:
        readiness = SequencedReadiness([True, True])
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=0,
            max_monitor_seconds=0,
            readiness=readiness,
            reset_window_start="13:55",
            reset_window_end="14:15",
            favorite_page_ready_policy="delay-only",
        )
        result = workflow.run()
        event_types = [event.event_type for event in result.events]
        self.assertIn("FAVORITE_PAGE_READINESS_SKIPPED", event_types)
        self.assertIn("CANCEL_REOPEN_DELAY_STARTED", event_types)
        self.assertIn("CANCEL_REOPEN_DELAY_COMPLETED", event_types)
        self.assertNotIn("WAITING_FOR_FAVORITE_PAGE", event_types)
        cancel_events = [
            event for event in result.events if event.event_type == "CLICK_EXECUTED" and event.target_id == "buy.cancel_button"
        ]
        reopen_after_cancel = next(
            event
            for event in result.events
            if event.event_type == "CLICK_EXECUTED"
            and event.target_id == "favorite.buy_open_button"
            and event.timestamp > cancel_events[0].timestamp
        )
        self.assertGreaterEqual((reopen_after_cancel.timestamp - cancel_events[0].timestamp).total_seconds(), 0.01)
        self.assertEqual(result.stop_reason, "reset_detected_monitor_test")

    def test_verify_policy_keeps_favorite_page_readiness_between_reopens(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(reader, mode="monitor-test", max_iterations=1)
        result = workflow.run()
        self.assertIn("WAITING_FOR_FAVORITE_PAGE", [event.event_type for event in result.events])

    def test_adaptive_pacing_disabled_preserves_current_timings(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(reader, mode="monitor-test", max_iterations=1)
        result = workflow.run()
        wait_event = next(event for event in result.events if event.event_type == "WAITING_FOR_BUY_WINDOW")
        self.assertEqual(wait_event.metadata["after_open_click_ms"], 10)
        self.assertNotIn("ADAPTIVE_PACING_MODE_SELECTED", [event.event_type for event in result.events])

    def test_adaptive_pacing_runs_fast_then_slow_and_returns_fast(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=3,
            adaptive_pacing_enabled=True,
            adaptive_pacing_fast_iterations=1,
            adaptive_pacing_slow_iterations=1,
            adaptive_pacing_slowdown_percent=300,
        )
        result = workflow.run()
        mode_events = [event for event in result.events if event.event_type == "ADAPTIVE_PACING_MODE_SELECTED"]
        timing_events = [event for event in result.events if event.event_type == "ADAPTIVE_PACING_EFFECTIVE_TIMINGS"]
        self.assertEqual([event.result for event in mode_events], ["fast", "slow", "fast"])
        self.assertEqual(timing_events[0].metadata["after_open_click_ms"], 10)
        self.assertEqual(timing_events[1].metadata["after_open_click_ms"], 30)
        self.assertEqual(timing_events[1].metadata["ocr_retry_delay_ms"], 30)
        self.assertEqual(timing_events[2].metadata["after_open_click_ms"], 10)
        self.assertIn("ADAPTIVE_PACING_SLOW_STARTED", [event.event_type for event in result.events])
        self.assertIn("ADAPTIVE_PACING_SLOW_ENDED", [event.event_type for event in result.events])

    def test_adaptive_pacing_does_not_multiply_row_select_by_default(self) -> None:
        reader = SequenceOcrReader(
            [price("18,900B", 18_900_000_000_000), price("18,900B", 18_900_000_000_000)],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=1,
            adaptive_pacing_enabled=True,
            adaptive_pacing_fast_iterations=1,
            adaptive_pacing_slow_iterations=1,
            adaptive_pacing_slowdown_percent=300,
        )
        result = workflow.run()
        settled = next(event for event in result.events if event.event_type == "PLAYER_SELECTION_SETTLED")
        self.assertEqual(settled.metadata["waited_ms"], 10)

    def test_unreadable_current_price_suppresses_cancel_and_aborts_by_default(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                None,  # type: ignore[list-item]
                None,  # type: ignore[list-item]
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=2,
            max_monitor_seconds=0,
            ocr_retry_limit=1,
            reset_window_start="13:55",
            reset_window_end="14:15",
            favorite_page_ready_policy="delay-only",
        )
        result = workflow.run()
        click_order = [event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"]
        event_types = [event.event_type for event in result.events]
        self.assertEqual(result.stop_reason, "buy_window_open_timeout")
        self.assertIn("BUY_WINDOW_OPEN_TIMEOUT", event_types)
        self.assertIn("BUY_WINDOW_OPEN_TIMEOUT_NO_CANCEL", event_types)
        self.assertIn("CANCEL_SUPPRESSED_BUY_WINDOW_NOT_PROVEN", event_types)
        self.assertEqual(click_order.count("buy.cancel_button"), 1)
        self.assertNotIn("buy.max_price_click", click_order)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertFalse(result.submission_guard.submission_attempted)

    def test_timeout_recovery_row_reload_clicks_anchor_then_configured_row(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                None,  # type: ignore[list-item]
                None,  # type: ignore[list-item]
                price("18,900B", 18_900_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=1,
            max_monitor_seconds=0,
            ocr_retry_limit=1,
            reset_window_start="13:55",
            reset_window_end="14:15",
            favorite_page_ready_policy="delay-only",
            timeout_recovery_policy="favorite-row-reload",
        )
        result = workflow.run()
        click_order = [event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"]
        event_types = [event.event_type for event in result.events]

        self.assertIn("TIMEOUT_RECOVERY_STARTED", event_types)
        self.assertIn("TIMEOUT_RECOVERY_COMPLETED", event_types)
        self.assertIn("CANCEL_SUPPRESSED_BUY_WINDOW_NOT_PROVEN", event_types)
        self.assertEqual(
            click_order,
            [
                "favorite.player_row_03",
                "favorite.buy_open_button",
                "buy.cancel_button",
                "favorite.buy_open_button",
                "favorite.player_row_01",
                "favorite.player_row_03",
            ],
        )
        self.assertNotIn("buy.max_price_click", click_order)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertFalse(result.submission_guard.submission_attempted)

    def test_timeout_recovery_respects_max_attempts(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                None,  # type: ignore[list-item]
                None,  # type: ignore[list-item]
                None,  # type: ignore[list-item]
                None,  # type: ignore[list-item]
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=5,
            max_monitor_seconds=0,
            ocr_retry_limit=1,
            reset_window_start="13:55",
            reset_window_end="14:15",
            favorite_page_ready_policy="delay-only",
            timeout_recovery_policy="favorite-row-reload",
            timeout_recovery_max_attempts=1,
        )
        result = workflow.run()
        event_types = [event.event_type for event in result.events]
        self.assertEqual(result.stop_reason, "buy_window_open_timeout")
        self.assertIn("TIMEOUT_RECOVERY_EXHAUSTED", event_types)
        self.assertEqual(result.submission_guard.confirmation_click_count, 0)

    def test_reset_window_summary_fields_are_written_to_journal(self) -> None:
        clock = VirtualClock()
        journal = BuyPriceReadJournal(
            run_id="journal-window-run",
            mode="monitor-test",
            favorite_row="favorite.player_row_03",
            workflow_started_at=clock.now(),
            clock=clock.now,
            monotonic=clock.monotonic,
            reset_window_start="13:55",
            reset_window_end="14:15",
            favorite_page_ready_policy="delay-only",
            after_cancel_click_ms=10,
        )
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="monitor-test",
            max_iterations=0,
            max_monitor_seconds=0,
            price_journal=journal,
            reset_window_start="13:55",
            reset_window_end="14:15",
            favorite_page_ready_policy="delay-only",
        )
        workflow.clock = clock.now
        workflow.monotonic = clock.monotonic
        workflow.sleeper = clock.sleep
        result = workflow.run()
        summary = journal.summary.to_dict()
        self.assertEqual(summary["reset_window_start"], "13:55:00")
        self.assertEqual(summary["reset_window_end"], "14:15:00")
        self.assertTrue(summary["reset_window_active"])
        self.assertFalse(summary["reset_window_expired"])
        self.assertEqual(summary["favorite_page_ready_policy"], "delay-only")
        self.assertEqual(summary["after_cancel_click_ms"], 10)
        self.assertEqual(summary["total_iterations"], result.iterations)
        self.assertEqual(summary["total_price_reads"], 1)

    def test_digit_template_source_remains_honored_in_reset_window_mode(self) -> None:
        source_reader = SequenceOcrReader(
            [price("999,000B", 999_000_000_000_000)],
            input_prices=[],
            order_rows=[],
        )
        digit_reader = FakeDigitTemplateDecisionReader(
            [
                price("451,000B", 451_000_000_000_000),
                price("451,000B", 451_000_000_000_000),
                price("452,000B", 452_000_000_000_000),
            ]
        )
        workflow, _, _ = build_workflow(
            source_reader,
            mode="monitor-test",
            max_iterations=0,
            max_monitor_seconds=0,
            max_price_ocr_source="digit-template",
            digit_template_decision_reader=digit_reader,
            reset_window_start="13:55",
            reset_window_end="14:15",
        )
        result = workflow.run()
        self.assertEqual(result.last_max_price.raw_text, "451,000B")
        self.assertEqual(result.current_max_price.raw_text, "452,000B")
        self.assertEqual([call["target"] for call in source_reader.calls if call["target"] == "buy.max_price"], [])

    def test_reset_price_test_clicks_max_price_once_and_skips_price_input_verification(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[
                None,
                price(
                    "19,800,000,000,000",
                    19_800_000_000_000,
                    target="buy.price_input",
                    parsed_type="price_full_numeric",
                ),
            ],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(reader, mode="reset-price-test", max_iterations=5, ocr_retry_limit=3)
        result = workflow.run()
        click_order = [
            event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"
        ]
        self.assertEqual(
            click_order,
            [
                "favorite.player_row_03",
                "favorite.buy_open_button",
                "buy.cancel_button",
                "favorite.buy_open_button",
                "buy.cancel_button",
                "favorite.buy_open_button",
                "buy.max_price_click",
            ],
        )
        self.assertEqual(click_order.count("buy.max_price_click"), 1)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertTrue(result.success)
        self.assertEqual(result.stop_reason, "reset_price_selection_complete")
        self.assertIsNone(result.price_input)
        self.assertEqual(result.reset_price_selection_guard.selection_click_count, 1)
        self.assertFalse(result.submission_guard.submission_attempted)
        self.assertEqual(result.submission_guard.confirmation_click_count, 0)
        input_calls = [call for call in reader.calls if call["target"] == "buy.price_input"]
        event_types = [event.event_type for event in result.events]
        self.assertEqual(len(input_calls), 0)
        self.assertIn("RESET_PRICE_SELECTION_GUARD_PASSED", event_types)
        self.assertIn("RESET_PRICE_SELECTION_COMPLETED", event_types)
        self.assertIn("RESET_PRICE_TEST_COMPLETED", event_types)
        self.assertNotIn("WAITING_FOR_PRICE_INPUT", event_types)
        self.assertNotIn("PRICE_INPUT_READ", event_types)
        self.assertNotIn("PRICE_INPUT_VERIFIED", event_types)

    def test_reset_price_test_no_reset_never_clicks_max_price(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("18,900B", 18_900_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(reader, mode="reset-price-test", max_iterations=1)
        result = workflow.run()
        click_order = [
            event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"
        ]
        self.assertEqual(result.stop_reason, "max_iterations")
        self.assertEqual(click_order.count("buy.max_price_click"), 0)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertFalse(result.submission_guard.submission_attempted)
        self.assertEqual(result.submission_guard.confirmation_click_count, 0)
        self.assertEqual(result.reset_price_selection_guard.selection_click_count, 0)

    def test_reset_price_test_ocr_no_read_never_clicks_max_price(self) -> None:
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                None,  # type: ignore[list-item]
                None,  # type: ignore[list-item]
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="reset-price-test",
            max_iterations=1,
            ocr_retry_limit=1,
        )
        result = workflow.run()
        click_order = [
            event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"
        ]
        self.assertEqual(result.stop_reason, "buy_window_open_timeout")
        self.assertIn("BUY_WINDOW_OPEN_TIMEOUT", [event.event_type for event in result.events])
        self.assertEqual(click_order.count("buy.max_price_click"), 0)
        self.assertNotIn("buy.confirm_button", click_order)
        input_calls = [call for call in reader.calls if call["target"] == "buy.price_input"]
        self.assertEqual(len(input_calls), 0)

    def test_reset_price_test_click_exception_does_not_retry_max_price(self) -> None:
        backend = FailingMouseBackend(fail_on_click=5)
        reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[
                price(
                    "19,800,000,000,000",
                    19_800_000_000_000,
                    target="buy.price_input",
                    parsed_type="price_full_numeric",
                )
            ],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(
            reader,
            mode="reset-price-test",
            max_iterations=5,
            mouse_backend=backend,
        )
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertEqual(backend.attempts, 5)
        self.assertTrue(result.reset_price_selection_guard.selection_attempted)
        self.assertEqual(result.reset_price_selection_guard.selection_click_count, 0)
        self.assertFalse(result.submission_guard.submission_attempted)

    def test_player_selection_settles_before_buy_open_click(self) -> None:
        reader = SequenceOcrReader(
            [price("18,900B", 18_900_000_000_000)],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(reader, mode="click-smoke-test")
        result = workflow.run()
        event_types = [event.event_type for event in result.events]
        buy_open_request_index = next(
            index
            for index, event in enumerate(result.events)
            if event.event_type == "CLICK_REQUESTED" and event.target_id == "favorite.buy_open_button"
        )
        self.assertLess(event_types.index("PLAYER_SELECTION_SETTLED"), buy_open_request_index)
        click_order = [
            event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"
        ]
        self.assertEqual(click_order[0], "favorite.player_row_03")
        self.assertEqual(click_order[1], "favorite.buy_open_button")

    def test_buy_window_readiness_uses_fresh_retries(self) -> None:
        reader = SequenceOcrReader(
            [None, price("18,900B", 18_900_000_000_000)],  # type: ignore[list-item]
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(reader, mode="click-smoke-test", ocr_retry_limit=2)
        result = workflow.run()
        self.assertTrue(result.success)
        self.assertEqual(reader.calls[0]["preprocess"], "none")
        self.assertEqual(reader.calls[1]["preprocess"], "grayscale")
        self.assertTrue(any(event.event_type == "BUY_WINDOW_NOT_READY" for event in result.events))
        timestamps = [
            event.metadata.get("fresh_capture_timestamp")
            for event in result.events
            if event.event_type in {"BUY_WINDOW_NOT_READY", "BUY_WINDOW_READY"}
        ]
        self.assertEqual(len(timestamps), 2)
        self.assertNotEqual(timestamps[0], timestamps[1])

    def test_price_read_journal_numbers_reads_and_writes_summary(self) -> None:
        log_path = Path("exports/logs/unit_buy_monitor_price_reads.log")
        actual_path: Path | None = None
        try:
            clock = VirtualClock()
            journal = BuyPriceReadJournal(
                run_id="journal-run",
                mode="monitor-test",
                favorite_row="favorite.player_row_03",
                workflow_started_at=clock.now(),
                clock=clock.now,
                monotonic=clock.monotonic,
                log_path=log_path,
                include_failed_price_reads=True,
            )
            actual_path = journal.actual_log_path
            reader = SequenceOcrReader(
                [
                    price("18,900B", 18_900_000_000_000),
                    None,  # type: ignore[list-item]
                    price("18,900B", 18_900_000_000_000),
                    price("19,800B", 19_800_000_000_000),
                ],
                input_prices=[],
                order_rows=[],
            )
            workflow, _, _ = build_workflow(
                reader,
                mode="monitor-test",
                max_iterations=3,
                price_journal=journal,
                ocr_retry_limit=2,
            )
            workflow.clock = clock.now
            workflow.monotonic = clock.monotonic
            workflow.sleeper = clock.sleep
            result = workflow.run()
            records = [record.to_dict() for record in journal.records]
            baseline = records[0]
            reads = [record for record in records if record["record_type"] == "CURRENT_MAX_PRICE"]
            failed = [record for record in records if record["record_type"] == "OCR_ATTEMPT_FAILED"]
            self.assertEqual(baseline["record_type"], "BASELINE")
            self.assertEqual(reads[0]["read_sequence"], 1)
            self.assertEqual(reads[1]["read_sequence"], 2)
            self.assertEqual(len(failed), 1)
            self.assertEqual(reads[0]["comparison_result"], "NO_RESET")
            self.assertEqual(reads[1]["comparison_result"], "RESET_DETECTED")
            self.assertEqual(reads[1]["last_base_value"], 18_900_000_000_000)
            self.assertIn("+00:00", reads[1]["timestamp"])
            self.assertEqual(journal.summary.total_current_price_reads, 2)
            self.assertFalse(journal.summary.submission_attempted)
            self.assertEqual(journal.summary.confirmation_click_count, 0)
            text = journal.actual_log_path.read_text(encoding="utf-8")
            self.assertIn("BASELINE", text)
            self.assertIn("READ #1", text)
            self.assertIn("SUMMARY", text)
            self.assertFalse(result.submission_guard.submission_attempted)
        finally:
            if actual_path is not None and actual_path.exists():
                actual_path.unlink()

    def test_price_read_log_path_rejects_protected_directories(self) -> None:
        with self.assertRaisesRegex(LiveBuyWorkflowError, "protected"):
            resolve_price_read_log_path(Path("assets/buy_monitor.log"), run_id="run")

    def test_execute_journal_includes_reset_to_submit_timing_lines(self) -> None:
        clock = VirtualClock()
        journal = BuyPriceReadJournal(
            run_id="timing-journal-run",
            mode="execute",
            favorite_row="favorite.player_row_03",
            workflow_started_at=clock.now(),
            clock=clock.now,
            monotonic=clock.monotonic,
        )
        workflow, _, _ = build_workflow(
            self.success_reader(),
            price_journal=journal,
        )
        workflow.clock = clock.now
        workflow.monotonic = clock.monotonic
        workflow.sleeper = clock.sleep
        result = workflow.run()
        record_types = [record.record_type for record in journal.records]
        summary = journal.summary.to_dict()

        self.assertTrue(result.success)
        self.assertIn("RESET_TIMING_STARTED", record_types)
        self.assertIn("RESET_CANDIDATE_TIMING", record_types)
        self.assertIn("RESET_PRICE_CLICK_TIMING", record_types)
        self.assertIn("BUY_CONFIRM_TIMING", record_types)
        self.assertIn("ORDER_ROW_TIMING", record_types)
        self.assertIn("FINAL_VERIFICATION_TIMING", record_types)
        self.assertIsNotNone(summary["ms_reset_detected_to_max_price_click"])
        self.assertIsNotNone(summary["ms_reset_detected_to_buy_confirm_click"])
        self.assertIsNotNone(summary["ms_reset_detected_to_order_row_parsed"])
        self.assertEqual(summary["confirmation_click_count"], 1)

    def test_price_read_console_output_is_concise(self) -> None:
        clock = VirtualClock()
        lines: list[str] = []
        journal = BuyPriceReadJournal(
            run_id="console-run",
            mode="monitor-test",
            favorite_row="favorite.player_row_03",
            workflow_started_at=clock.now(),
            clock=clock.now,
            monotonic=clock.monotonic,
            console_output=lines.append,
        )
        journal.record_baseline(price("18,900B", 18_900_000_000_000))
        journal.record_current(
            value=price("18,900B", 18_900_000_000_000),
            last_value=price("18,900B", 18_900_000_000_000),
            iteration=1,
            elapsed_monitor_ms=100,
            comparison_result="NO_RESET",
            fresh_capture_timestamp=clock.now().isoformat(),
            submission_attempted=False,
            confirmation_click_count=0,
        )
        self.assertEqual(lines[0], "[13:59:00.000] BASELINE - LastMaxPrice=18,900B")
        self.assertEqual(lines[1], "[13:59:00.000] READ #1 - CurrentMaxPrice=18,900B - NO_RESET")
        self.assertNotIn("metadata", "\n".join(lines))

    def test_price_read_journal_records_reset_price_and_input(self) -> None:
        clock = VirtualClock()
        lines: list[str] = []
        journal = BuyPriceReadJournal(
            run_id="reset-price-run",
            mode="reset-price-test",
            favorite_row="favorite.player_row_03",
            workflow_started_at=clock.now(),
            clock=clock.now,
            monotonic=clock.monotonic,
            console_output=lines.append,
        )
        current = price("19,800B", 19_800_000_000_000)
        input_value = price(
            "19,800,000,000,000",
            19_800_000_000_000,
            target="buy.price_input",
            parsed_type="price_full_numeric",
        )
        journal.record_reset_price_click_intent(
            value=current,
            selection_attempted=True,
            selection_click_count=0,
            submission_attempted=False,
            confirmation_click_count=0,
        )
        clicked = journal.record_reset_price_clicked(
            value=current,
            selection_attempted=True,
            selection_click_count=1,
            submission_attempted=False,
            confirmation_click_count=0,
        )
        input_record = journal.record_price_input_read(
            value=input_value,
            expected=current,
            result="PRICE_INPUT_VERIFIED",
            polling_attempt=2,
            elapsed_ms=100,
            fresh_capture_timestamp=clock.now().isoformat(),
            selection_attempted=True,
            selection_click_count=1,
            submission_attempted=False,
            confirmation_click_count=0,
        )
        summary = journal.write_summary(
            workflow_stopped_at=clock.now(),
            monitoring_started_at=clock.now(),
            baseline=price("18,900B", 18_900_000_000_000),
            current=current,
            reset_detected=True,
            reset_detected_at=clock.now(),
            reset_iteration=3,
            final_result="PRICE_INPUT_VERIFIED",
            submission_attempted=False,
            confirmation_click_count=0,
            reset_price_selection_attempted=True,
            reset_price_selection_click_count=1,
            price_input=input_value,
            price_input_matches=True,
        )
        self.assertEqual(clicked.to_dict()["record_type"], "RESET_PRICE_CLICKED")
        self.assertEqual(input_record.to_dict()["price_input_base_value"], 19_800_000_000_000)
        self.assertTrue(input_record.to_dict()["price_input_matches"])
        self.assertTrue(summary.reset_price_selection_attempted)
        self.assertEqual(summary.reset_price_selection_click_count, 1)
        self.assertEqual(summary.price_input_raw, "19,800,000,000,000")
        self.assertIn("RESET_PRICE_CLICKED - SelectedPrice=19,800B", "\n".join(lines))
        self.assertIn("PRICE_INPUT - Raw=19,800,000,000,000 - PRICE_INPUT_VERIFIED", "\n".join(lines))

    def test_console_foreground_initially_does_not_abort_and_waits_for_game(self) -> None:
        reader = SequenceOcrReader(
            [price("19,800B", 19_800_000_000_000)],
            input_prices=[],
            order_rows=[],
        )
        foreground = ForegroundSequence([200, 200, 100, 100, 100])
        workflow, mouse, _ = build_workflow(
            reader,
            mode="click-smoke-test",
            foreground_reader=foreground,
            foreground_timeout_ms=200,
            foreground_poll_ms=20,
            foreground_stable_ms=40,
        )
        result = workflow.run()
        event_types = [event.event_type for event in result.events]
        self.assertIn("WAITING_FOR_GAME_FOREGROUND", event_types)
        self.assertIn("GAME_FOREGROUND_ACQUIRED", event_types)
        self.assertTrue(result.success)
        self.assertEqual(len(mouse.clicks), 3)

    def test_no_click_occurs_while_other_window_is_foreground(self) -> None:
        reader = SequenceOcrReader([], input_prices=[], order_rows=[])
        workflow, mouse, _ = build_workflow(
            reader,
            mode="click-smoke-test",
            foreground_reader=ForegroundSequence([200, 200, 200, 200, 200]),
            foreground_timeout_ms=60,
            foreground_poll_ms=20,
            foreground_stable_ms=20,
        )
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertFalse(mouse.clicks)
        self.assertTrue(any(event.event_type == "FOREGROUND_ACQUIRE_TIMEOUT" for event in result.events))

    def test_foreground_stability_resets_after_flicker(self) -> None:
        reader = SequenceOcrReader(
            [price("19,800B", 19_800_000_000_000)],
            input_prices=[],
            order_rows=[],
        )
        foreground = ForegroundSequence([200, 100, 200, 100, 100, 100])
        workflow, _, _ = build_workflow(
            reader,
            mode="click-smoke-test",
            foreground_reader=foreground,
            foreground_timeout_ms=200,
            foreground_poll_ms=20,
            foreground_stable_ms=40,
        )
        result = workflow.run()
        acquired = next(event for event in result.events if event.event_type == "GAME_FOREGROUND_ACQUIRED")
        self.assertGreaterEqual(acquired.metadata["stable_elapsed_ms"], 40)

    def test_wrong_hwnd_after_arming_aborts_without_clicks(self) -> None:
        provider = SequencedWindowProvider([[candidate(hwnd=100)], [candidate(hwnd=101)]])
        reader = SequenceOcrReader([], input_prices=[], order_rows=[])
        workflow, mouse, _ = build_workflow(
            reader,
            mode="click-smoke-test",
            provider=provider,
            foreground_reader=ForegroundSequence([200, 101]),
        )
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertFalse(mouse.clicks)
        self.assertTrue(any(event.event_type == "ARMED_WINDOW_CHANGED" for event in result.events))

    def test_minimized_armed_window_during_handoff_aborts_without_clicks(self) -> None:
        provider = SequencedWindowProvider([[candidate(hwnd=100)], [candidate(hwnd=100, minimized=True)]])
        reader = SequenceOcrReader([], input_prices=[], order_rows=[])
        workflow, mouse, _ = build_workflow(
            reader,
            mode="click-smoke-test",
            provider=provider,
            foreground_reader=ForegroundSequence([200, 100]),
        )
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertFalse(mouse.clicks)
        self.assertTrue(any(event.event_type == "ARMED_WINDOW_INVALID" for event in result.events))

    def test_hidden_armed_window_during_handoff_aborts_without_clicks(self) -> None:
        provider = SequencedWindowProvider([[candidate(hwnd=100)], [candidate(hwnd=100, visible=False)]])
        reader = SequenceOcrReader([], input_prices=[], order_rows=[])
        workflow, mouse, _ = build_workflow(
            reader,
            mode="click-smoke-test",
            provider=provider,
            foreground_reader=ForegroundSequence([200, 100]),
        )
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertFalse(mouse.clicks)
        self.assertTrue(any(event.event_type == "ARMED_WINDOW_INVALID" for event in result.events))

    def test_geometry_drift_during_handoff_aborts_without_clicks(self) -> None:
        provider = SequencedWindowProvider([[candidate(hwnd=100)], [candidate(hwnd=100, width=1800)]])
        reader = SequenceOcrReader([], input_prices=[], order_rows=[])
        workflow, mouse, _ = build_workflow(
            reader,
            mode="click-smoke-test",
            provider=provider,
            foreground_reader=ForegroundSequence([200, 100]),
        )
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertFalse(mouse.clicks)
        self.assertTrue(any(event.event_type == "ARMED_WINDOW_INVALID" for event in result.events))

    def test_quantity_equal_to_threshold_is_not_success(self) -> None:
        workflow, _, _ = build_workflow(self.success_reader(quantity=5))
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.VERIFICATION_FAILED)
        self.assertEqual(result.submission_guard.confirmation_click_count, 1)

    def test_post_submit_price_mismatch_is_verification_failed(self) -> None:
        reader = self.success_reader(quantity=2)
        reader.order_rows = [LiveOrderRowRead("19,900B 2", 19_900_000_000_000, 2)]
        workflow, _, _ = build_workflow(reader)
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.VERIFICATION_FAILED)
        self.assertEqual(result.submission_guard.confirmation_click_count, 1)

    def test_configured_threshold_three_is_exclusive(self) -> None:
        workflow, _, _ = build_workflow(self.success_reader(quantity=3), threshold=3)
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.VERIFICATION_FAILED)

    def test_execute_skips_price_input_verification_before_confirm(self) -> None:
        reader = self.success_reader()
        reader.input_prices = [
            price("19,000B", 19_000_000_000_000, target="buy.price_input"),
            None,
        ]
        workflow, mouse, _ = build_workflow(reader)
        result = workflow.run()
        self.assertTrue(result.success)
        self.assertIsNone(result.price_input)
        self.assertFalse([call for call in reader.calls if call["target"] == "buy.price_input"])
        event_types = [event.event_type for event in result.events]
        self.assertNotIn("WAITING_FOR_PRICE_INPUT", event_types)
        self.assertNotIn("PRICE_INPUT_READ", event_types)
        self.assertNotIn("PRICE_INPUT_VERIFIED", event_types)
        profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)
        confirm = profile.click_targets["buy.confirm_button"]
        self.assertIn((confirm.center_x + 7, confirm.center_y + 30, "left"), mouse.clicks)

    def test_submit_fast_path_disabled_preserves_current_submit_events(self) -> None:
        workflow, _, _ = build_workflow(self.success_reader())
        result = workflow.run()
        event_types = [event.event_type for event in result.events]
        self.assertTrue(result.success)
        self.assertNotIn("SUBMIT_FAST_PATH_STARTED", event_types)
        self.assertNotIn("SUBMIT_FAST_AFTER_MAX_PRICE_WAIT_STARTED", event_types)
        self.assertIn("SUBMISSION_PRECHECK_PASSED", event_types)
        self.assertIn("BUY_CONFIRM_CLICKED", event_types)

    def test_submit_fast_path_uses_configured_after_max_price_click_delay(self) -> None:
        workflow, _, _ = build_workflow(
            self.success_reader(),
            submit_fast_path=True,
            submit_fast_after_max_price_click_ms=0,
        )
        result = workflow.run()
        wait_event = next(
            event for event in result.events if event.event_type == "SUBMIT_FAST_AFTER_MAX_PRICE_WAIT_STARTED"
        )
        summary = result.metadata["submit_fast_timing"]
        self.assertTrue(result.success)
        self.assertEqual(wait_event.metadata["delay_ms"], 0)
        self.assertEqual(summary["SubmitFastAfterMaxPriceClickMs"], 0)
        self.assertEqual(summary["MsSubmitFastMaxPriceClickToWaitCompleted"], 0)

    def test_submit_fast_force_fast_timing_ignores_adaptive_slow_multiplier(self) -> None:
        workflow, _, _ = build_workflow(
            self.success_reader(),
            submit_fast_path=True,
            submit_fast_force_fast_timing=True,
            adaptive_pacing_enabled=True,
            adaptive_pacing_fast_iterations=1,
            adaptive_pacing_slow_iterations=5,
            adaptive_pacing_slowdown_percent=300,
        )
        result = workflow.run()
        mode_events = [event for event in result.events if event.event_type == "ADAPTIVE_PACING_MODE_SELECTED"]
        wait_event = next(
            event for event in result.events if event.event_type == "SUBMIT_FAST_AFTER_MAX_PRICE_WAIT_STARTED"
        )
        self.assertEqual([event.result for event in mode_events], ["fast", "slow"])
        self.assertEqual(wait_event.metadata["adaptive_pacing_mode"], "slow")
        self.assertEqual(wait_event.metadata["delay_ms"], 10)

    def test_submit_fast_precomputes_static_prechecks_before_reset(self) -> None:
        workflow, _, _ = build_workflow(
            self.success_reader(),
            submit_fast_path=True,
            submit_fast_precompute_static_prechecks=True,
        )
        result = workflow.run()
        event_types = [event.event_type for event in result.events]
        self.assertLess(
            event_types.index("SUBMIT_FAST_STATIC_PRECHECK_READY"),
            event_types.index("RESET_DETECTED"),
        )
        self.assertIn("SUBMIT_FAST_DYNAMIC_PRECHECK_PASSED", event_types)

    def test_submit_fast_dynamic_prechecks_keep_confirm_ready_and_resolve(self) -> None:
        readiness = SequencedReadiness([True, True, True, True, True, True, True, True])
        workflow, _, _ = build_workflow(
            self.success_reader(),
            readiness=readiness,
            submit_fast_path=True,
        )
        result = workflow.run()
        event_types = [event.event_type for event in result.events]
        self.assertTrue(result.success)
        self.assertGreaterEqual(readiness.confirm_calls, 1)
        self.assertIn("SUBMIT_FAST_CONFIRM_BUTTON_READY_STARTED", event_types)
        self.assertIn("SUBMIT_FAST_CONFIRM_BUTTON_READY_PASSED", event_types)
        self.assertIn("SUBMIT_FAST_CONFIRM_RESOLVE_STARTED", event_types)
        self.assertIn("SUBMIT_FAST_CONFIRM_RESOLVE_COMPLETED", event_types)
        self.assertIn("CLICK_ALLOWED", event_types)

    def test_submit_fast_skip_confirm_ready_does_not_call_readiness_but_still_confirms(self) -> None:
        readiness = SequencedReadiness([True, True, True, True, True, True, True, True])
        workflow, _, _ = build_workflow(
            self.success_reader(),
            readiness=readiness,
            submit_fast_path=True,
            submit_fast_after_max_price_click_ms=50,
            submit_fast_skip_confirm_button_ready=True,
        )
        result = workflow.run()
        event_types = [event.event_type for event in result.events]
        click_order = [event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"]

        self.assertTrue(result.success)
        self.assertEqual(readiness.confirm_calls, 0)
        self.assertIn("SUBMIT_FAST_CONFIRM_BUTTON_READY_SKIPPED", event_types)
        self.assertNotIn("SUBMIT_FAST_CONFIRM_BUTTON_READY_STARTED", event_types)
        self.assertNotIn("SUBMIT_FAST_CONFIRM_BUTTON_READY_PASSED", event_types)
        self.assertIn("SUBMIT_FAST_CONFIRM_RESOLVE_STARTED", event_types)
        self.assertIn("SUBMIT_FAST_CONFIRM_RESOLVE_COMPLETED", event_types)
        self.assertEqual(click_order.count("buy.confirm_button"), 1)
        self.assertEqual(result.submission_guard.confirmation_click_count, 1)

    def test_submit_fast_skip_confirm_ready_under_50_ack_event_is_emitted(self) -> None:
        workflow, _, _ = build_workflow(
            self.success_reader(),
            submit_fast_path=True,
            submit_fast_after_max_price_click_ms=20,
            submit_fast_skip_confirm_button_ready=True,
            allow_submit_fast_readiness_skip_under_50ms=True,
        )
        result = workflow.run()
        event_types = [event.event_type for event in result.events]
        skip_event = next(
            event for event in result.events if event.event_type == "SUBMIT_FAST_CONFIRM_BUTTON_READY_SKIPPED"
        )

        self.assertTrue(result.success)
        self.assertIn("SUBMIT_FAST_CONFIRM_BUTTON_READY_SKIP_UNDER_50MS_ACKNOWLEDGED", event_types)
        self.assertEqual(skip_event.metadata["submit_fast_after_max_price_click_ms"], 20)
        self.assertTrue(skip_event.metadata["risk_acknowledged"])

    def test_submit_fast_skip_confirm_ready_resolve_failure_blocks_confirm(self) -> None:
        workflow, _, _ = build_workflow(
            self.success_reader(),
            submit_fast_path=True,
            submit_fast_after_max_price_click_ms=50,
            submit_fast_skip_confirm_button_ready=True,
        )
        original_resolve = workflow.verifier.resolve_click

        def fail_resolve(target_id: str):
            if target_id == "buy.confirm_button" and workflow.reset_selection_guard.selection_click_count == 1:
                raise LiveBuyWorkflowError("resolve failed")
            return original_resolve(target_id)

        workflow.verifier.resolve_click = fail_resolve  # type: ignore[method-assign]
        result = workflow.run()
        click_order = [event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"]
        event_types = [event.event_type for event in result.events]

        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertIn("SUBMIT_FAST_CONFIRM_BUTTON_READY_SKIPPED", event_types)
        self.assertEqual(click_order.count("buy.max_price_click"), 1)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertFalse(result.submission_guard.submission_attempted)

    def test_submit_fast_skip_confirm_ready_window_failure_blocks_confirm(self) -> None:
        workflow, _, _ = build_workflow(
            self.success_reader(),
            submit_fast_path=True,
            submit_fast_after_max_price_click_ms=50,
            submit_fast_skip_confirm_button_ready=True,
        )
        original_verify = workflow.verifier.verify_window

        def fail_verify():
            if workflow.reset_selection_guard.selection_click_count == 1:
                raise LiveBuyWorkflowError("window failed")
            return original_verify()

        workflow.verifier.verify_window = fail_verify  # type: ignore[method-assign]
        result = workflow.run()
        click_order = [event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"]
        event_types = [event.event_type for event in result.events]

        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertNotIn("SUBMIT_FAST_CONFIRM_BUTTON_READY_SKIPPED", event_types)
        self.assertEqual(click_order.count("buy.max_price_click"), 1)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertFalse(result.submission_guard.submission_attempted)

    def test_submit_fast_skip_confirm_ready_confirmation_count_guard_blocks_confirm(self) -> None:
        workflow, _, _ = build_workflow(
            self.success_reader(),
            submit_fast_path=True,
            submit_fast_after_max_price_click_ms=50,
            submit_fast_skip_confirm_button_ready=True,
        )
        original_verify = workflow.verifier.verify_window

        def poison_confirmation_count_after_selection():
            if workflow.reset_selection_guard.selection_click_count == 1:
                workflow.guard.confirmation_click_count = 1
            return original_verify()

        workflow.verifier.verify_window = poison_confirmation_count_after_selection  # type: ignore[method-assign]
        result = workflow.run()
        click_order = [event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"]

        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertEqual(click_order.count("buy.max_price_click"), 1)
        self.assertNotIn("buy.confirm_button", click_order)

    def test_submit_fast_skip_confirm_ready_does_not_retry_confirm_after_click_failure(self) -> None:
        backend = FailingMouseBackend(fail_on_click=4)
        workflow, mouse, _ = build_workflow(
            self.success_reader(),
            mouse_backend=backend,
            submit_fast_path=True,
            submit_fast_after_max_price_click_ms=50,
            submit_fast_skip_confirm_button_ready=True,
        )
        result = workflow.run()
        click_order = [event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"]

        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertEqual(click_order.count("buy.confirm_button"), 0)
        self.assertEqual(backend.attempts, 4)
        self.assertFalse(result.submission_guard.submission_attempted)
        self.assertEqual(result.submission_guard.confirmation_click_count, 0)

    def test_submit_fast_skip_confirm_ready_preserves_monitor_and_reset_price_restrictions(self) -> None:
        monitor_reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        monitor, _, _ = build_workflow(monitor_reader, mode="monitor-test", max_iterations=2)
        monitor_result = monitor.run()
        reset_reader = SequenceOcrReader(
            [
                price("18,900B", 18_900_000_000_000),
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        reset, _, _ = build_workflow(reset_reader, mode="reset-price-test", max_iterations=2)
        reset_result = reset.run()
        monitor_clicks = [event.target_id for event in monitor_result.events if event.event_type == "CLICK_EXECUTED"]
        reset_clicks = [event.target_id for event in reset_result.events if event.event_type == "CLICK_EXECUTED"]

        self.assertNotIn("buy.max_price_click", monitor_clicks)
        self.assertNotIn("buy.confirm_button", monitor_clicks)
        self.assertIn("buy.max_price_click", reset_clicks)
        self.assertNotIn("buy.confirm_button", reset_clicks)

    def test_submit_fast_submission_intent_precedes_confirm_click(self) -> None:
        workflow, _, _ = build_workflow(self.success_reader(), submit_fast_path=True)
        result = workflow.run()
        events = result.events
        intent_index = next(i for i, event in enumerate(events) if event.event_type == "SUBMISSION_INTENT_RECORDED")
        confirm_index = next(
            i
            for i, event in enumerate(events)
            if event.event_type == "CLICK_EXECUTED" and event.target_id == "buy.confirm_button"
        )
        self.assertLess(intent_index, confirm_index)
        self.assertEqual(result.submission_guard.confirmation_click_count, 1)

    def test_submit_fast_defers_noncritical_flush_until_after_confirm(self) -> None:
        workflow, _, _ = build_workflow(
            self.success_reader(),
            submit_fast_path=True,
            submit_fast_defer_noncritical_flush=True,
        )
        result = workflow.run()
        events = result.events
        confirm_index = next(
            i
            for i, event in enumerate(events)
            if event.event_type == "BUY_CONFIRM_CLICKED"
        )
        deferred_index = next(
            i for i, event in enumerate(events) if event.event_type == "SUBMIT_FAST_DEFERRED_FLUSH_STARTED"
        )
        self.assertGreater(deferred_index, confirm_index)
        self.assertIn("SUBMIT_FAST_NONCRITICAL_FLUSH_DEFERRED", [event.event_type for event in events])

    def test_submit_fast_dynamic_precheck_failure_blocks_confirm(self) -> None:
        readiness = ConfirmNotReady()
        workflow, _, _ = build_workflow(
            self.success_reader(),
            readiness=readiness,
            submit_fast_path=True,
        )
        result = workflow.run()
        click_order = [event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"]
        event_types = [event.event_type for event in result.events]
        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertEqual(click_order.count("buy.max_price_click"), 1)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertIn("SUBMIT_FAST_CONFIRM_BUTTON_READY_STARTED", event_types)
        self.assertNotIn("SUBMISSION_INTENT_RECORDED", event_types)
        self.assertFalse(result.submission_guard.submission_attempted)

    def test_submit_fast_timing_fields_are_in_result_and_journal_summary(self) -> None:
        clock = VirtualClock()
        journal = BuyPriceReadJournal(
            run_id="submit-fast-summary-run",
            mode="execute",
            favorite_row="favorite.player_row_03",
            workflow_started_at=clock.now(),
            clock=clock.now,
            monotonic=clock.monotonic,
        )
        workflow, _, _ = build_workflow(
            self.success_reader(),
            price_journal=journal,
            submit_fast_path=True,
            submit_fast_after_max_price_click_ms=0,
        )
        workflow.clock = clock.now
        workflow.monotonic = clock.monotonic
        workflow.sleeper = clock.sleep
        result = workflow.run()
        metadata = result.metadata["submit_fast_timing"]
        summary = journal.summary.to_dict()
        self.assertTrue(metadata["SubmitFastPathEnabled"])
        self.assertTrue(summary["submit_fast_path_enabled"])
        self.assertIsNotNone(metadata["SubmitFastConfirmButtonReadyStartedAt"])
        self.assertIsNotNone(summary["submit_fast_confirm_button_ready_started_at"])
        self.assertIsNotNone(metadata["MsSubmitFastConfirmButtonReadyDuration"])
        self.assertGreaterEqual(metadata["MsSubmitFastResetDetectedToConfirmClicked"], 0)
        self.assertGreaterEqual(summary["ms_submit_fast_reset_detected_to_confirm_clicked"], 0)

    def test_submit_fast_skip_timing_fields_are_in_result_and_journal_summary(self) -> None:
        clock = VirtualClock()
        journal = BuyPriceReadJournal(
            run_id="submit-fast-skip-summary-run",
            mode="execute",
            favorite_row="favorite.player_row_03",
            workflow_started_at=clock.now(),
            clock=clock.now,
            monotonic=clock.monotonic,
        )
        workflow, _, _ = build_workflow(
            self.success_reader(),
            price_journal=journal,
            submit_fast_path=True,
            submit_fast_after_max_price_click_ms=50,
            submit_fast_skip_confirm_button_ready=True,
        )
        workflow.clock = clock.now
        workflow.monotonic = clock.monotonic
        workflow.sleeper = clock.sleep
        result = workflow.run()
        metadata = result.metadata["submit_fast_timing"]
        summary = journal.summary.to_dict()

        self.assertTrue(metadata["SubmitFastConfirmButtonReadySkipped"])
        self.assertTrue(metadata["SubmitFastSkipConfirmButtonReady"])
        self.assertIsNotNone(metadata["SubmitFastConfirmButtonReadySkippedAt"])
        self.assertEqual(metadata["MsSubmitFastConfirmButtonReadyDuration"], 0)
        self.assertTrue(summary["submit_fast_confirm_button_ready_skipped"])
        self.assertTrue(summary["submit_fast_skip_confirm_button_ready"])
        self.assertEqual(summary["ms_submit_fast_confirm_button_ready_duration"], 0)

    def test_reset_candidate_rejected_never_clicks_max_price_or_confirm(self) -> None:
        reader = SequenceOcrReader(
            [
                price("140,000B", 140_000_000_000_000),
                price("14,000B", 14_000_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(reader, max_iterations=1, reset_ratio_min=0.5, reset_ratio_max=1.5)
        result = workflow.run()
        click_order = [event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"]
        event_types = [event.event_type for event in result.events]
        self.assertIn("RESET_CANDIDATE_REJECTED", event_types)
        self.assertNotIn("buy.max_price_click", click_order)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertFalse(result.submission_guard.submission_attempted)
        self.assertEqual(result.submission_guard.confirmation_click_count, 0)

    def test_execute_missing_trusted_token_aborts_before_any_click(self) -> None:
        workflow, _, _ = build_workflow(
            self.success_reader(),
            trusted_max_price_click_token=None,
        )
        result = workflow.run()
        click_order = [event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"]
        event_types = [event.event_type for event in result.events]
        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertIn("TRUSTED_MAX_PRICE_CLICK_TOKEN_MISSING", event_types)
        self.assertFalse(click_order)
        self.assertFalse(result.submission_guard.submission_attempted)

    def test_execute_digit_template_source_drives_submit_path_without_source_fallback(self) -> None:
        source_reader = SequenceOcrReader(
            [
                price("999,000B", 999_000_000_000_000),
                price("1,999,000B", 1_999_000_000_000_000),
            ],
            input_prices=[],
            order_rows=[LiveOrderRowRead("452,000B 2", 452_000_000_000_000, 2)],
        )
        digit_reader = FakeDigitTemplateDecisionReader(
            [
                price("451,000B", 451_000_000_000_000),
                price("451,000B", 451_000_000_000_000),
                price("452,000B", 452_000_000_000_000),
                price("452,000B", 452_000_000_000_000),
            ]
        )
        workflow, _, _ = build_workflow(
            source_reader,
            max_price_ocr_source="digit-template",
            digit_template_decision_reader=digit_reader,
            reset_ratio_min=0.95,
            reset_ratio_max=1.05,
        )
        result = workflow.run()
        self.assertTrue(result.success)
        self.assertEqual(result.last_max_price.raw_text, "451,000B")
        self.assertEqual(result.current_max_price.raw_text, "452,000B")
        self.assertEqual([call for call in source_reader.calls if call["target"] == "buy.max_price"], [])
        self.assertEqual([call["phase"] for call in digit_reader.calls], ["baseline", "current", "current", "post_submit"])

    def test_execute_digit_template_no_read_does_not_fallback_or_submit(self) -> None:
        source_reader = SequenceOcrReader(
            [price("452,000B", 452_000_000_000_000)],
            input_prices=[],
            order_rows=[],
        )
        digit_reader = FakeDigitTemplateDecisionReader(
            [
                price("451,000B", 451_000_000_000_000),
                None,
                None,
            ]
        )
        workflow, _, _ = build_workflow(
            source_reader,
            max_price_ocr_source="digit-template",
            digit_template_decision_reader=digit_reader,
            max_iterations=1,
        )
        result = workflow.run()
        click_order = [event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"]
        self.assertEqual([call for call in source_reader.calls if call["target"] == "buy.max_price"], [])
        self.assertNotIn("buy.max_price_click", click_order)
        self.assertNotIn("buy.confirm_button", click_order)
        self.assertFalse(result.submission_guard.submission_attempted)

    def test_fast_ocr_runs_before_robust_fallback(self) -> None:
        reader = self.success_reader()
        reader.max_prices.insert(0, None)  # type: ignore[arg-type]
        workflow, _, _ = build_workflow(reader)
        result = workflow.run()
        self.assertTrue(result.success)
        self.assertEqual(reader.calls[0]["preprocess"], "none")
        self.assertFalse(reader.calls[0]["robust"])
        self.assertTrue(reader.calls[1]["robust"])

    def test_post_submit_order_ocr_failure_never_resubmits(self) -> None:
        reader = self.success_reader()
        reader.order_rows = [None, None]
        workflow, mouse, _ = build_workflow(reader)
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.SUBMITTED_NOT_VERIFIED)
        self.assertEqual(result.submission_guard.confirmation_click_count, 1)
        self.assertEqual(len(mouse.clicks), 9)

    def test_confirm_exception_keeps_attempted_true_and_never_retries(self) -> None:
        backend = FailingMouseBackend(fail_on_click=8)
        workflow, _, _ = build_workflow(self.success_reader(), mouse_backend=backend)
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.ERROR_AFTER_SUBMIT)
        self.assertTrue(result.submission_guard.submission_attempted)
        self.assertEqual(result.submission_guard.confirmation_click_count, 0)
        self.assertEqual(backend.attempts, 8)

    def test_favorite_page_timeout_after_submit_never_resubmits(self) -> None:
        readiness = SequencedReadiness([True, True, True, True, True])
        workflow, mouse, _ = build_workflow(self.success_reader(), readiness=readiness)
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.SUBMITTED_NOT_VERIFIED)
        click_order = [
            event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"
        ]
        self.assertEqual(click_order.count("buy.confirm_button"), 1)
        self.assertEqual(len(mouse.clicks), 8)

    def test_missing_submit_gates_prevent_confirm(self) -> None:
        workflow, _, _ = build_workflow(self.success_reader(), real_actions=False)
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertFalse(result.submission_guard.submission_attempted)
        click_order = [
            event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"
        ]
        self.assertNotIn("buy.confirm_button", click_order)

    def test_max_iterations_stops_cleanly(self) -> None:
        reader = SequenceOcrReader(
            [
                price("19,800B", 19_800_000_000_000),
                price("19,800B", 19_800_000_000_000),
            ],
            input_prices=[],
            order_rows=[],
        )
        workflow, _, _ = build_workflow(reader, max_iterations=1)
        result = workflow.run()
        self.assertEqual(result.stop_reason, "max_iterations")
        self.assertFalse(result.submission_guard.submission_attempted)

    def test_emergency_stop_prevents_future_clicks(self) -> None:
        workflow, mouse, _ = build_workflow(self.success_reader())
        workflow.stop_requested = lambda: True
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertFalse(mouse.clicks)

    def test_ctrl_c_records_emergency_and_stops_clicking(self) -> None:
        workflow, mouse, _ = build_workflow(self.success_reader())

        def interrupt(seconds: float) -> None:
            raise KeyboardInterrupt

        workflow.sleeper = interrupt
        result = workflow.run()
        self.assertEqual(result.stop_reason, "emergency_stop")
        self.assertFalse(mouse.clicks)
        self.assertTrue(any(event.event_type == "EMERGENCY_STOP" for event in result.events))

    def test_result_serialization_is_stable(self) -> None:
        workflow, _, _ = build_workflow(self.success_reader())
        data = workflow.run().to_dict()
        self.assertEqual(data["workflow"], "buy")
        self.assertEqual(data["submission_guard"]["confirmation_click_count"], 1)
        self.assertTrue(data["events"])
        self.assertEqual(data["metadata"]["state_history"][0], "WAITING_FOR_START")
        self.assertEqual(data["metadata"]["state_history"][-1], "SUCCESS")

    def test_invalid_state_transition_is_rejected(self) -> None:
        workflow, _, _ = build_workflow(self.success_reader())
        with self.assertRaisesRegex(LiveBuyWorkflowError, "Invalid live BUY state transition"):
            workflow._set_state(LiveBuyState.SUCCESS)

    def test_source_has_no_direct_mouse_or_keyboard_price_entry(self) -> None:
        source = (ROOT / "src/fc_auto/workflow/live_buy_workflow.py").read_text(encoding="utf-8")
        for forbidden in (
            "pyautogui",
            "SetCursorPos",
            "mouse_event",
            "SetForegroundWindow",
            "alt+tab",
            ".type_text(",
            "WriteProcessMemory",
            "packet",
            "inject",
            "hook",
            "random.",
        ):
            self.assertNotIn(forbidden, source)
        self.assertNotIn("sell.", source.lower())


if __name__ == "__main__":
    unittest.main()
