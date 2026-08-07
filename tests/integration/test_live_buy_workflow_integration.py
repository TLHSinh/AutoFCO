from __future__ import annotations

from datetime import datetime, timedelta, timezone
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
from fc_auto.workflow.buy_state_verifier import BuyStateVerifier
from fc_auto.workflow.live_buy_models import (
    LiveBuyConfig,
    LiveBuySchedule,
    LiveBuyTiming,
    LiveOrderRowRead,
    LivePriceRead,
)
from fc_auto.workflow.live_buy_workflow import LiveBuyWorkflow


ROOT = Path(__file__).resolve().parents[2]
PROFILE_PATH = ROOT / "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json"


class FakeWindowProvider:
    def __init__(self) -> None:
        self.window = GameWindowCandidate(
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

    def enumerate_windows(self, *, include_hidden: bool = False):
        return (self.window,)

    def get_window(self, hwnd: int):
        return self.window if hwnd == self.window.hwnd else None

    def move_resize_window(self, hwnd: int, left: int, top: int, width: int, height: int):
        return False


class ForegroundSequence:
    def __init__(self, values: list[int]) -> None:
        self.values = list(values)
        self.calls: list[int] = []

    def __call__(self) -> int:
        value = self.values.pop(0) if self.values else self.calls[-1] if self.calls else 0
        self.calls.append(value)
        return value


class FakeReadiness:
    def favorite_page_ready(self, snapshot) -> bool:
        return True

    def confirm_button_ready(self, snapshot) -> bool:
        return True


class FakeMouseBackend:
    def __init__(self) -> None:
        self.clicks: list[tuple[int, int, str]] = []

    def move_to(self, x: int, y: int) -> None:
        pass

    def click(self, x: int, y: int, button: str) -> None:
        self.clicks.append((x, y, button))


class FakeOcrReader:
    def __init__(self) -> None:
        self.max_prices = [
            _price("19,800B", 19_800_000_000_000),
            _price("19,800B", 19_800_000_000_000),
            _price("20,000B", 20_000_000_000_000),
            _price("20,000B", 20_000_000_000_000),
        ]
        self.input_prices = [
            _price(
                "20,000,000,000,000",
                20_000_000_000_000,
                target="buy.price_input",
                parsed_type="price_full_numeric",
            ),
            _price(
                "20,000,000,000,000",
                20_000_000_000_000,
                target="buy.price_input",
                parsed_type="price_full_numeric",
            ),
        ]

    def read_price(self, target_id: str, *, preprocessing_mode: str, robust_fallback: bool):
        values = self.max_prices if target_id == "buy.max_price" else self.input_prices
        return values.pop(0)

    def read_order_row(
        self,
        *,
        preprocessing_mode: str,
        robust_fallback: bool,
        use_split_row_fallback: bool,
    ):
        return LiveOrderRowRead("20,000B 2", 20_000_000_000_000, 2)


class MonitorFakeOcrReader(FakeOcrReader):
    def __init__(self) -> None:
        self.max_prices = [
            _price("18,900B", 18_900_000_000_000),
            _price("18,900B", 18_900_000_000_000),
            _price("18,900B", 18_900_000_000_000),
            _price("19,800B", 19_800_000_000_000),
        ]
        self.input_prices = []


class ResetPriceFakeOcrReader(FakeOcrReader):
    def __init__(self) -> None:
        self.max_prices = [
            _price("18,900B", 18_900_000_000_000),
            _price("18,900B", 18_900_000_000_000),
            _price("18,900B", 18_900_000_000_000),
            _price("19,800B", 19_800_000_000_000),
        ]
        self.input_prices = [
            None,
            _price(
                "19,800,000,000,000",
                19_800_000_000_000,
                target="buy.price_input",
                parsed_type="price_full_numeric",
            ),
        ]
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
        return values.pop(0)

class VirtualClock:
    def __init__(self) -> None:
        self.base = datetime(2026, 7, 13, tzinfo=timezone.utc)
        self.elapsed = 0.0

    def now(self) -> datetime:
        return self.base + timedelta(seconds=self.elapsed)

    def monotonic(self) -> float:
        return self.elapsed

    def sleep(self, seconds: float) -> None:
        self.elapsed += seconds


def _price(raw: str, value: int, *, target: str = "buy.max_price", parsed_type: str = "price_b_suffix"):
    return LivePriceRead(
        target_id=target,
        raw_text=raw,
        base_value=value,
        parsed_type=parsed_type,
        b_value=value // 1_000_000_000 if parsed_type == "price_b_suffix" else None,
    )


class LiveBuyWorkflowIntegrationTests(unittest.TestCase):
    def test_fake_window_capture_ocr_mouse_flow_submits_exactly_once(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)
        window_provider = FakeWindowProvider()
        foreground = ForegroundSequence([999, 999, 100, 100, 100])
        verifier = BuyStateVerifier(
            profile=profile,
            window_provider=window_provider,
            foreground_hwnd_reader=foreground,
            dpi_awareness_service=DpiAwarenessService(dpi_reader=lambda hwnd: 96),
            readiness_provider=FakeReadiness(),
        )
        mouse_backend = FakeMouseBackend()
        safety = SafetyController(max_retry=1000)
        safety.mark_running()
        executor = ActionExecutor(
            mouse_controller=MouseController(backend=mouse_backend, dry_run=False),
            keyboard_controller=KeyboardController(dry_run=True),
            safety_controller=safety,
            safety_policy=SafetyPolicy(
                mode=SafetyMode.PRODUCTION,
                production_enabled=True,
                allowed_action_types=("click",),
            ),
            require_safety_decisions=True,
        )
        clock = VirtualClock()
        workflow = LiveBuyWorkflow(
            config=LiveBuyConfig(
                mode="execute",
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
                    max_iterations=10,
                    foreground_acquire_timeout_ms=200,
                    foreground_poll_ms=20,
                    foreground_stable_ms=40,
                ),
                enable_real_actions=True,
                allow_submit_buy=True,
                confirm_submit_token="CONFIRM_SINGLE_BUY",
                trusted_max_price_click_token="TRUST_BUY_MAX_PRICE_CLICK",
                interactive_arm_confirmed=True,
                reset_ratio_min=0.5,
                reset_ratio_max=1.5,
            ),
            verifier=verifier,
            ocr_reader=FakeOcrReader(),
            action_executor=executor,
            clock=clock.now,
            monotonic=clock.monotonic,
            sleeper=clock.sleep,
            run_id="integration-run",
        )

        result = workflow.run()

        click_order = [
            event.target_id for event in result.events if event.event_type == "CLICK_EXECUTED"
        ]
        event_types = [event.event_type for event in result.events]
        self.assertTrue(result.success)
        self.assertIn("WAITING_FOR_GAME_FOREGROUND", event_types)
        self.assertIn("GAME_FOREGROUND_ACQUIRED", event_types)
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
                "buy.confirm_button",
                "favorite.buy_open_button",
            ],
        )
        self.assertEqual(click_order.count("buy.confirm_button"), 1)
        self.assertEqual(result.submission_guard.confirmation_click_count, 1)
        self.assertEqual(len(mouse_backend.clicks), len(click_order))

    def test_monitor_test_foreground_handoff_then_detects_reset_without_submit(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)
        window_provider = FakeWindowProvider()
        foreground = ForegroundSequence([999, 999, 100, 100, 100])
        verifier = BuyStateVerifier(
            profile=profile,
            window_provider=window_provider,
            foreground_hwnd_reader=foreground,
            dpi_awareness_service=DpiAwarenessService(dpi_reader=lambda hwnd: 96),
            readiness_provider=FakeReadiness(),
        )
        mouse_backend = FakeMouseBackend()
        safety = SafetyController(max_retry=1000)
        safety.mark_running()
        executor = ActionExecutor(
            mouse_controller=MouseController(backend=mouse_backend, dry_run=False),
            keyboard_controller=KeyboardController(dry_run=True),
            safety_controller=safety,
            safety_policy=SafetyPolicy(
                mode=SafetyMode.PRODUCTION,
                production_enabled=True,
                allowed_action_types=("click",),
            ),
            require_safety_decisions=True,
        )
        clock = VirtualClock()
        workflow = LiveBuyWorkflow(
            config=LiveBuyConfig(
                mode="monitor-test",
                favorite_row_index=3,
                schedule=LiveBuySchedule(start_now=True),
                timing=LiveBuyTiming(
                    after_row_select_ms=1000,
                    buy_window_open_timeout_ms=4000,
                    after_open_click_ms=700,
                    after_cancel_click_ms=10,
                    favorite_page_timeout_ms=100,
                    ocr_retry_delay_ms=150,
                    loop_delay_ms=100,
                    max_monitor_seconds=30,
                    max_iterations=5,
                    foreground_acquire_timeout_ms=200,
                    foreground_poll_ms=20,
                    foreground_stable_ms=40,
                ),
                enable_real_actions=True,
                interactive_arm_confirmed=True,
            ),
            verifier=verifier,
            ocr_reader=MonitorFakeOcrReader(),
            action_executor=executor,
            clock=clock.now,
            monotonic=clock.monotonic,
            sleeper=clock.sleep,
            run_id="monitor-integration-run",
        )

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
        self.assertIn("GAME_FOREGROUND_ACQUIRED", [event.event_type for event in result.events])
        self.assertIn("RESET_DETECTED", [event.event_type for event in result.events])
        self.assertEqual(result.current_max_price.raw_text, "19,800B")
        self.assertFalse(result.submission_guard.submission_attempted)
        self.assertEqual(result.submission_guard.confirmation_click_count, 0)
        self.assertNotIn("buy.max_price_click", click_order)
        self.assertNotIn("buy.confirm_button", click_order)

    def test_reset_price_test_selects_reset_price_once_without_price_input_or_submit(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)
        window_provider = FakeWindowProvider()
        foreground = ForegroundSequence([999, 999, 100, 100, 100])
        verifier = BuyStateVerifier(
            profile=profile,
            window_provider=window_provider,
            foreground_hwnd_reader=foreground,
            dpi_awareness_service=DpiAwarenessService(dpi_reader=lambda hwnd: 96),
            readiness_provider=FakeReadiness(),
        )
        mouse_backend = FakeMouseBackend()
        safety = SafetyController(max_retry=1000)
        safety.mark_running()
        executor = ActionExecutor(
            mouse_controller=MouseController(backend=mouse_backend, dry_run=False),
            keyboard_controller=KeyboardController(dry_run=True),
            safety_controller=safety,
            safety_policy=SafetyPolicy(
                mode=SafetyMode.PRODUCTION,
                production_enabled=True,
                allowed_action_types=("click",),
            ),
            require_safety_decisions=True,
        )
        clock = VirtualClock()
        reader = ResetPriceFakeOcrReader()
        workflow = LiveBuyWorkflow(
            config=LiveBuyConfig(
                mode="reset-price-test",
                favorite_row_index=3,
                schedule=LiveBuySchedule(start_now=True),
                timing=LiveBuyTiming(
                    after_row_select_ms=1000,
                    buy_window_open_timeout_ms=4000,
                    after_open_click_ms=700,
                    after_cancel_click_ms=10,
                    after_max_price_click_ms=150,
                    favorite_page_timeout_ms=100,
                    ocr_retry_delay_ms=150,
                    price_input_verify_timeout_ms=2500,
                    price_input_poll_ms=100,
                    price_input_stable_reads=1,
                    loop_delay_ms=100,
                    max_monitor_seconds=30,
                    max_iterations=5,
                    foreground_acquire_timeout_ms=200,
                    foreground_poll_ms=20,
                    foreground_stable_ms=40,
                ),
                enable_real_actions=True,
                interactive_arm_confirmed=True,
            ),
            verifier=verifier,
            ocr_reader=reader,
            action_executor=executor,
            clock=clock.now,
            monotonic=clock.monotonic,
            sleeper=clock.sleep,
            run_id="reset-price-integration-run",
        )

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
                "buy.max_price_click",
            ],
        )
        self.assertTrue(result.success)
        self.assertEqual(result.stop_reason, "reset_price_selection_complete")
        self.assertEqual(result.current_max_price.raw_text, "19,800B")
        self.assertIsNone(result.price_input)
        self.assertEqual(result.reset_price_selection_guard.selection_click_count, 1)
        self.assertFalse(result.submission_guard.submission_attempted)
        self.assertEqual(result.submission_guard.confirmation_click_count, 0)
        self.assertNotIn("buy.confirm_button", click_order)
        input_calls = [call for call in reader.calls if call["target"] == "buy.price_input"]
        self.assertEqual(len(input_calls), 0)
        event_types = [event.event_type for event in result.events]
        self.assertIn("RESET_PRICE_SELECTION_COMPLETED", event_types)
        self.assertNotIn("PRICE_INPUT_VERIFIED", event_types)


if __name__ == "__main__":
    unittest.main()
