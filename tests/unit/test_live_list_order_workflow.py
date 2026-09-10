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
from fc_auto.workflow.list_order_state_verifier import ListOrderStateVerifier
from fc_auto.workflow.buy_price_read_journal import BuyPriceReadJournal
from fc_auto.workflow.live_buy_models import LiveBuySchedule, LiveBuyTiming, LiveOrderRowRead, LivePriceRead
from fc_auto.workflow.live_list_order_models import LiveListOrderConfig
from fc_auto.workflow.live_list_order_workflow import LiveListOrderWorkflow


ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json"


class VirtualClock:
    def __init__(self) -> None:
        self.elapsed = 0.0
        self.base = datetime(2026, 9, 9, 12, 0, tzinfo=timezone.utc)

    def now(self):
        from datetime import timedelta
        return self.base + timedelta(seconds=self.elapsed)

    def monotonic(self):
        return self.elapsed

    def sleep(self, seconds: float):
        self.elapsed += seconds


class WindowProvider:
    def __init__(self) -> None:
        self.window = GameWindowCandidate(
            hwnd=101,
            title="FC ONLINE",
            class_name="FIFAKC",
            process_id=1,
            process_name="fczf.exe",
            window_rect=GameWindowRect(0, 0, 1616, 938),
            client_bounds=GameClientBounds(rect=GameWindowRect(0, 0, 1600, 900), origin_x=8, origin_y=30),
            visible=True,
            minimized=False,
        )

    def enumerate_windows(self, *, include_hidden=False):
        return (self.window,)

    def get_window(self, hwnd):
        return self.window if hwnd == self.window.hwnd else None

    def move_resize_window(self, hwnd, left, top, width, height):
        return False


class Ready:
    def __init__(self, mouse_backend: "MouseBackend") -> None:
        self.mouse_backend = mouse_backend
        self.confirm_calls = 0
        self.list_order_calls = 0

    def list_order_page_ready(self, snapshot, reorder_target_id):
        self.list_order_calls += 1
        return len(self.mouse_backend.moves) >= self.list_order_calls

    def order_confirm_button_ready(self, snapshot, side):
        self.confirm_calls += 1
        return True


class MouseBackend:
    def __init__(self) -> None:
        self.clicks: list[tuple[int, int, str]] = []
        self.moves: list[tuple[int, int]] = []
        self.actions: list[tuple[str, int, int]] = []

    def move_to(self, x, y):
        self.moves.append((x, y))
        self.actions.append(("move", x, y))

    def click(self, x, y, button):
        self.clicks.append((x, y, button))
        self.actions.append(("click", x, y))


class OcrReader:
    def __init__(self, prices, rows) -> None:
        self.prices = list(prices)
        self.rows = list(rows)
        self.targets: list[str] = []

    def read_price(self, target_id, *, preprocessing_mode, robust_fallback):
        self.targets.append(target_id)
        return self.prices.pop(0) if self.prices else None

    def read_order_row(self, target_id, *, preprocessing_mode, robust_fallback, use_split_row_fallback):
        self.targets.append(target_id)
        return self.rows.pop(0) if self.rows else None


def price(value: int, target: str) -> LivePriceRead:
    return LivePriceRead(target_id=target, raw_text=str(value), base_value=value, parsed_type="price_suffix")


class LiveListOrderWorkflowTests(unittest.TestCase):
    def test_profile_has_six_in_bounds_reorder_targets(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(PROFILE)
        report = profile.validate_profile()
        findings = {(item.category, item.target_id): item for item in report.findings}
        for index in range(1, 7):
            target_id = f"list_order.reorder_button_row_{index:02d}"
            self.assertTrue(findings[("click_target", target_id)].valid)
            self.assertEqual("ready", findings[("click_target", target_id)].status)
        self.assertEqual(11, profile.table_contracts["list_order.player_rows_area"]["visible_row_count"])
        self.assertEqual(6, profile.table_contracts["list_order.player_rows_area"]["supported_reorder_rows"])

    def test_buy_execute_reuses_modal_loop_and_confirms_once(self) -> None:
        workflow, backend, readiness, ocr = self._workflow("buy", quantity=4)
        result = workflow.run()
        self.assertTrue(result.success)
        self.assertEqual(1, result.submission_guard["confirmation_click_count"])
        self.assertEqual(1, result.selection_guard["selection_click_count"])
        self.assertEqual(
            [
                (1242, 227),
                (1204, 721),
                (1242, 227),
                (1250, 375),
                (1033, 721),
                (1242, 227),
            ],
            [(x - 8, y - 30) for x, y, _ in backend.clicks],
        )
        events = [item.event_type for item in result.events]
        self.assertLess(events.index("SUBMISSION_INTENT_RECORDED"), events.index("BUY_CONFIRM_CLICKED"))
        self.assertNotIn("buy.price_input", ocr.targets)
        self.assertEqual(1, readiness.confirm_calls)
        local_actions = [(action, x - 8, y - 30) for action, x, y in backend.actions]
        self.assertEqual(("move", 1242, 227), local_actions[0])
        self.assertEqual(("click", 1242, 227), local_actions[1])
        self.assertEqual(3, len(backend.moves))
        self.assertEqual(3, readiness.list_order_calls)
        hover_waits = [
            item
            for item in result.events
            if item.event_type == "REORDER_BUTTON_HOVER_WAIT_COMPLETED"
        ]
        self.assertEqual([20, 20, 20], [event.metadata["delay_ms"] for event in hover_waits])

    def test_explicit_skip_bypasses_only_reorder_readiness(self) -> None:
        workflow, backend, readiness, _ = self._workflow(
            "buy",
            skip_reorder_readiness=True,
        )

        result = workflow.run()

        self.assertTrue(result.success)
        self.assertEqual(0, readiness.list_order_calls)
        self.assertEqual(3, len(backend.moves))
        self.assertEqual(6, len(backend.clicks))
        skipped = [
            event
            for event in result.events
            if event.event_type == "LIST_ORDER_REORDER_BUTTON_READY_SKIPPED"
        ]
        self.assertEqual(3, len(skipped))
        self.assertTrue(all(event.metadata["risk_acknowledged"] for event in skipped))
        self.assertTrue(all(event.metadata["skipped_check"] == "verifier.list_order_page_ready" for event in skipped))

    def test_buy_price_journal_matches_favorite_console_format(self) -> None:
        console: list[str] = []
        target = "buy.max_price"
        reads = [
            LivePriceRead(
                target_id=target,
                raw_text="1.31B",
                base_value=1_310_000_000,
                parsed_type="price_suffix",
                confidence=0.58,
                metadata={"max_price_ocr_source": "digit-template"},
            ),
            LivePriceRead(
                target_id=target,
                raw_text="1.31B",
                base_value=1_310_000_000,
                parsed_type="price_suffix",
                confidence=0.57,
                metadata={"max_price_ocr_source": "digit-template"},
            ),
            price(1_200_000_000, target),
            price(1_200_000_000, target),
        ]
        workflow, _, _, _ = self._workflow(
            "buy",
            mode="monitor-test",
            prices=reads,
            price_console=console.append,
        )

        workflow.run()

        self.assertIn(
            "BASELINE | LastMaxPrice=1.31B | base=1310000000 | confidence=0.58 | source=digit-template",
            console[0],
        )
        self.assertIn(
            "READ #1 | iteration=1 | CurrentMaxPrice=1.31B | base=1310000000 | LastMaxPrice=1.31B | result=NO_RESET | confidence=0.57 | source=digit-template",
            console[1],
        )

    def test_sell_price_journal_uses_min_price_labels(self) -> None:
        console: list[str] = []
        workflow, _, _, _ = self._workflow(
            "sell",
            price_console=console.append,
        )

        workflow.run()

        self.assertIn("LastMinPrice=1000000", console[0])
        self.assertIn("CurrentMinPrice=900000", console[1])
        self.assertIn("LastMinPrice=1000000", console[1])

    def test_sell_execute_uses_min_price_and_quantity_below_three(self) -> None:
        workflow, backend, _, ocr = self._workflow("sell", quantity=2)
        result = workflow.run()
        self.assertTrue(result.success)
        self.assertEqual(1, result.submission_guard["confirmation_click_count"])
        local_clicks = [(x - 8, y - 30) for x, y, _ in backend.clicks]
        self.assertIn((1250, 371), local_clicks)
        self.assertIn((1038, 733), local_clicks)
        self.assertIn("sell.min_price", ocr.targets)
        self.assertIn("sell.order_table_first_row", ocr.targets)
        self.assertNotIn("sell.price_input", ocr.targets)

    def test_sell_quantity_three_is_submitted_not_verified(self) -> None:
        workflow, _, _, _ = self._workflow("sell", quantity=3)
        result = workflow.run()
        self.assertFalse(result.success)
        self.assertEqual("SUBMITTED_NOT_VERIFIED", result.final_state.value)
        self.assertEqual(1, result.submission_guard["confirmation_click_count"])

    def test_monitor_test_never_selects_price_or_confirms(self) -> None:
        workflow, backend, _, _ = self._workflow("buy", mode="monitor-test")
        result = workflow.run()
        self.assertFalse(result.success)
        self.assertEqual("STOPPED", result.final_state.value)
        self.assertEqual(0, result.selection_guard["selection_click_count"])
        self.assertEqual(0, result.submission_guard["confirmation_click_count"])
        local_clicks = [(x - 8, y - 30) for x, y, _ in backend.clicks]
        self.assertEqual([(1242, 227), (1204, 721), (1242, 227)], local_clicks)

    def test_sell_reset_price_test_clicks_min_once_and_never_confirms(self) -> None:
        workflow, backend, _, _ = self._workflow("sell", mode="reset-price-test")
        result = workflow.run()
        self.assertFalse(result.success)
        self.assertEqual(1, result.selection_guard["selection_click_count"])
        self.assertEqual(0, result.submission_guard["confirmation_click_count"])
        local_clicks = [(x - 8, y - 30) for x, y, _ in backend.clicks]
        self.assertEqual([(1242, 227), (1208, 733), (1242, 227), (1250, 371)], local_clicks)

    def test_unvalidated_execute_capability_is_rejected_by_config(self) -> None:
        with self.assertRaisesRegex(Exception, "unvalidated List Order capability"):
            self._config("buy", capability="unvalidated")

    def test_unvalidated_monitor_capability_requires_explicit_diagnostic_opt_in(self) -> None:
        with self.assertRaisesRegex(Exception, "unvalidated List Order capability"):
            self._config("buy", capability="unvalidated", mode="monitor-test")

        config = self._config(
            "buy",
            capability="unvalidated",
            mode="monitor-test",
            allow_unvalidated_profile_diagnostic=True,
        )
        self.assertTrue(config.allow_unvalidated_profile_diagnostic)

    def test_modal_timeout_never_blind_cancels_or_retries_reorder(self) -> None:
        workflow, backend, _, _ = self._workflow("buy", prices=[])
        result = workflow.run()
        self.assertFalse(result.success)
        local_clicks = [(x - 8, y - 30) for x, y, _ in backend.clicks]
        self.assertEqual([(1242, 227)], local_clicks)

    def _workflow(
        self,
        side: str,
        *,
        quantity: int = 1,
        prices=None,
        mode: str = "execute",
        skip_reorder_readiness: bool = False,
        price_console=None,
    ):
        clock = VirtualClock()
        provider = WindowProvider()
        backend = MouseBackend()
        readiness = Ready(backend)
        profile = FixedCoordinateProfile.load_from_path(PROFILE)
        verifier = ListOrderStateVerifier(
            profile=profile,
            window_provider=provider,
            title_contains="FC ONLINE",
            tolerance_px=0,
            dpi_awareness_service=DpiAwarenessService(
                platform_name="linux",
                dpi_reader=lambda hwnd: 96,
            ),
            physical_capture_compatible=True,
            foreground_hwnd_reader=lambda: 101,
            platform_name="linux",
            readiness_provider=readiness,
        )
        safety = SafetyController(max_retry=100)
        safety.mark_running()
        executor = ActionExecutor(
            mouse_controller=MouseController(backend=backend, dry_run=False),
            keyboard_controller=KeyboardController(dry_run=True),
            safety_controller=safety,
            safety_policy=SafetyPolicy(
                mode=SafetyMode.PRODUCTION,
                production_enabled=True,
                allowed_action_types=("click", "move_to"),
            ),
            require_safety_decisions=True,
        )
        target = f"{side}.{'max_price' if side == 'buy' else 'min_price'}"
        reads = prices if prices is not None else [price(1_000_000, target), price(900_000, target), price(900_000, target)]
        ocr = OcrReader(reads, [LiveOrderRowRead(raw_text="row", price_base_value=900_000, quantity=quantity)])
        config = self._config(
            side,
            mode=mode,
            skip_reorder_readiness=skip_reorder_readiness,
        )
        journal = BuyPriceReadJournal(
            run_id="list-order-test",
            mode=mode,
            favorite_row=config.reorder_target_id,
            workflow_started_at=clock.now(),
            clock=clock.now,
            monotonic=clock.monotonic,
            console_output=price_console,
            price_kind="max" if side == "buy" else "min",
            full_console_lines=True,
        ) if price_console is not None else None
        workflow = LiveListOrderWorkflow(
            config=config,
            verifier=verifier,
            ocr_reader=ocr,
            action_executor=executor,
            price_journal=journal,
            clock=clock.now,
            monotonic=clock.monotonic,
            sleeper=clock.sleep,
        )
        return workflow, backend, readiness, ocr

    def _config(
        self,
        side: str,
        *,
        capability: str = "validated",
        mode: str = "execute",
        allow_unvalidated_profile_diagnostic: bool = False,
        skip_reorder_readiness: bool = False,
    ) -> LiveListOrderConfig:
        is_buy = side == "buy"
        execute = mode == "execute"
        return LiveListOrderConfig(
            side=side,
            mode=mode,
            list_order_row_index=1,
            schedule=LiveBuySchedule(start_now=True),
            timing=LiveBuyTiming(
                after_row_select_ms=10,
                buy_window_open_timeout_ms=30,
                after_open_click_ms=10,
                after_cancel_click_ms=10,
                after_max_price_click_ms=10,
                after_confirm_click_ms=10,
                post_submit_reopen_delay_ms=10,
                post_submit_verify_timeout_ms=30,
                post_submit_verify_poll_ms=10,
                order_row_ocr_retry_limit=1,
                order_row_ocr_retry_delay_ms=10,
                favorite_page_timeout_ms=30,
                ocr_retry_delay_ms=10,
                price_input_verify_timeout_ms=30,
                price_input_poll_ms=20,
                price_input_stable_reads=1,
                loop_delay_ms=0,
                max_monitor_seconds=10,
                max_iterations=5,
                foreground_acquire_timeout_ms=60,
                foreground_poll_ms=20,
                foreground_stable_ms=20,
                timeout_recovery_anchor_row_delay_ms=10,
            ),
            enable_real_actions=True,
            allow_submit_buy=execute and is_buy,
            allow_submit_sell=execute and not is_buy,
            confirm_submit_token=("CONFIRM_SINGLE_BUY" if is_buy else "CONFIRM_SINGLE_SELL") if execute else None,
            trusted_price_click_token=("TRUST_BUY_MAX_PRICE_CLICK" if is_buy else "TRUST_SELL_MIN_PRICE_CLICK") if execute else None,
            interactive_arm_confirmed=True,
            reset_ratio_min=0.7 if execute else None,
            reset_ratio_max=1.5 if execute else None,
            workflow_capability_status=capability,
            allow_unvalidated_profile_diagnostic=allow_unvalidated_profile_diagnostic,
            skip_reorder_button_readiness=skip_reorder_readiness,
        )


if __name__ == "__main__":
    unittest.main()
