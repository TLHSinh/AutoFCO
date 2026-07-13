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
from fc_auto.workflow.live_buy_models import (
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

    def favorite_page_ready(self, snapshot) -> bool:
        return self.favorite_values.pop(0) if self.favorite_values else False

    def confirm_button_ready(self, snapshot) -> bool:
        return True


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


def price(raw: str, value: int, *, target: str = "buy.max_price", parsed_type: str = "price_b_suffix"):
    return LivePriceRead(
        target_id=target,
        raw_text=raw,
        base_value=value,
        parsed_type=parsed_type,
        b_value=value // 1_000_000_000 if parsed_type == "price_b_suffix" else None,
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
            max_monitor_seconds=10,
            max_iterations=max_iterations,
            foreground_acquire_timeout_ms=foreground_timeout_ms,
            foreground_poll_ms=foreground_poll_ms,
            foreground_stable_ms=foreground_stable_ms,
        ),
        success_quantity_less_than=threshold,
        ocr_retry_limit=ocr_retry_limit,
        enable_real_actions=real_actions,
        allow_submit_buy=real_actions and mode == "execute",
        confirm_submit_token=(
            "CONFIRM_SINGLE_BUY" if real_actions and mode == "execute" else None
        ),
        interactive_arm_confirmed=real_actions,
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
    )
    return workflow, mouse_backend, window_provider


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

    def test_monitor_test_submit_permission_is_always_false(self) -> None:
        config = LiveBuyConfig(
            mode="monitor-test",
            favorite_row_index=3,
            schedule=LiveBuySchedule(start_now=True),
            enable_real_actions=True,
            allow_submit_buy=True,
            confirm_submit_token="CONFIRM_SINGLE_BUY",
            interactive_arm_confirmed=True,
        )
        self.assertFalse(config.submit_permission)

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
        self.assertEqual(resolved.local_point, {"x": 475, "y": 360})
        self.assertEqual(resolved.screen_point, {"x": 482, "y": 390})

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
    def success_reader(self, *, quantity: int = 2) -> SequenceOcrReader:
        return SequenceOcrReader(
            [
                price("19,800B", 19_800_000_000_000),
                price("19,800B", 19_800_000_000_000),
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

    def test_configured_threshold_three_is_exclusive(self) -> None:
        workflow, _, _ = build_workflow(self.success_reader(quantity=3), threshold=3)
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.VERIFICATION_FAILED)

    def test_mismatched_price_input_prevents_confirm(self) -> None:
        reader = self.success_reader()
        reader.input_prices = [
            price("19,000B", 19_000_000_000_000, target="buy.price_input"),
            None,
        ]
        workflow, mouse, _ = build_workflow(reader)
        result = workflow.run()
        self.assertEqual(result.final_state, LiveBuyState.ABORTED)
        self.assertFalse(result.submission_guard.submission_attempted)
        profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)
        confirm = profile.click_targets["buy.confirm_button"]
        self.assertNotIn((confirm.center_x + 7, confirm.center_y + 30, "left"), mouse.clicks)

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
