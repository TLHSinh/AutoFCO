from __future__ import annotations

from copy import deepcopy
import inspect
import unittest

from fc_auto.domain.enums import ActionType, StopReason, WorkflowState
from fc_auto.workflow.sell_workflow import SellWorkflowMock, SellWorkflowMockResult
from fc_auto.workflow.workflow_context import WorkflowContext


class FakeMinPriceSource:
    def __init__(self, *, base_price: int, current_prices: list[int]) -> None:
        self.base_price = base_price
        self.current_prices = list(current_prices)
        self.base_reads = 0
        self.current_reads = 0

    def read_base_min_price(self, context: WorkflowContext) -> int:
        self.base_reads += 1
        return self.base_price

    def read_current_min_price(self, context: WorkflowContext) -> int:
        self.current_reads += 1
        if not self.current_prices:
            raise RuntimeError("No more fake current prices.")
        return self.current_prices.pop(0)


class FakeSellSubmitter:
    def __init__(self, *, succeeds: bool = True) -> None:
        self.succeeds = succeeds
        self.submitted_prices: list[int] = []

    def submit_sell_order(self, context: WorkflowContext, price: int) -> bool:
        self.submitted_prices.append(price)
        return self.succeeds


def make_context(*, max_retry: int = 5) -> WorkflowContext:
    return WorkflowContext(
        action_type=ActionType.SELL,
        player_row=2,
        quantity=1,
        max_retry=max_retry,
    )


class SellWorkflowMockTests(unittest.TestCase):
    def test_successful_sell_mock_when_price_changes(self) -> None:
        context = make_context()
        price_source = FakeMinPriceSource(
            base_price=114000,
            current_prices=[114000, 114000, 110000],
        )
        submitter = FakeSellSubmitter()

        result = SellWorkflowMock(context, price_source, submitter).run()

        self.assertTrue(result.success)
        self.assertEqual(result.status, WorkflowState.SUCCESS)
        self.assertEqual(result.reason, StopReason.SELL_SUCCESS)
        self.assertEqual(result.target_price, 110000)
        self.assertEqual(submitter.submitted_prices, [110000])

    def test_official_region_first_trace_metadata_is_reported(self) -> None:
        result = SellWorkflowMock(
            make_context(),
            FakeMinPriceSource(base_price=114000, current_prices=[114000, 110000]),
            FakeSellSubmitter(),
        ).run()

        official = result.metadata["official_workflow"]

        self.assertIn("MANUAL_FAVORITE_PAGE_PRECONDITION", result.events)
        self.assertIn("LAST_MIN_PRICE_READ", result.events)
        self.assertIn("CURRENT_MIN_PRICE_READ", result.events)
        self.assertIn("SELL_CANCEL_REOPEN_LOOP", result.events)
        self.assertIn("PRICE_INPUT_VERIFIED", result.events)
        self.assertIn("SELL_ORDER_TABLE_FIRST_ROW_VERIFIED", result.events)
        self.assertIn("SELL_SUCCESS_RULE_PRICE_EQ_CURRENT_MIN_PRICE_AND_QUANTITY_LT_3", result.events)
        self.assertEqual(official["user_precondition"], "favorite_page_already_open")
        self.assertEqual(official["click_source"], "semantic_region_center")
        self.assertEqual(official["template_role"], "evidence_only")
        self.assertEqual(official["ocr_role"], "future_price_data")
        self.assertEqual(official["price_tracking"]["last_price_label"], "LastMinPrice")
        self.assertEqual(official["price_tracking"]["current_price_label"], "CurrentMinPrice")
        self.assertEqual(official["unchanged_price_loop"]["cancel_region_id"], "S06")
        self.assertEqual(official["unchanged_price_loop"]["reopen_region_id"], "R05")
        self.assertEqual(official["success_verification"]["table_row"], "first")
        self.assertEqual(official["success_verification"]["region_id"], "S08")
        self.assertEqual(
            official["success_verification"]["condition"],
            "price == CurrentMinPrice and quantity < 3",
        )
        self.assertIn("compare_CurrentMinPrice_to_LastMinPrice", official["trace_labels"])

    def test_retry_when_price_remains_unchanged(self) -> None:
        context = make_context()
        price_source = FakeMinPriceSource(
            base_price=114000,
            current_prices=[114000, 114000, 110000],
        )

        result = SellWorkflowMock(context, price_source, FakeSellSubmitter()).run()

        self.assertEqual(result.attempts, 2)
        self.assertEqual(price_source.current_reads, 3)
        self.assertIn("PRICE_UNCHANGED", result.events)
        self.assertIn("SELL_WINDOW_REOPENED", result.events)

    def test_stop_on_max_retry_reached(self) -> None:
        context = make_context(max_retry=3)
        price_source = FakeMinPriceSource(
            base_price=114000,
            current_prices=[114000, 114000, 114000, 110000],
        )
        submitter = FakeSellSubmitter()

        result = SellWorkflowMock(context, price_source, submitter).run()

        self.assertFalse(result.success)
        self.assertEqual(result.status, WorkflowState.STOPPED)
        self.assertEqual(result.reason, StopReason.MAX_RETRY_EXCEEDED)
        self.assertEqual(result.attempts, 3)
        self.assertEqual(submitter.submitted_prices, [])

    def test_stop_on_reset_window_ended(self) -> None:
        result = SellWorkflowMock(
            make_context(),
            FakeMinPriceSource(base_price=114000, current_prices=[110000]),
            FakeSellSubmitter(),
            stop_context_provider=lambda context: {"reset_window_ended": True},
        ).run()

        self.assertEqual(result.status, WorkflowState.STOPPED)
        self.assertEqual(result.reason, StopReason.RESET_WINDOW_ENDED)

    def test_stop_on_user_stop(self) -> None:
        result = SellWorkflowMock(
            make_context(),
            FakeMinPriceSource(base_price=114000, current_prices=[110000]),
            FakeSellSubmitter(),
            stop_context_provider=lambda context: {"user_stop_requested": True},
        ).run()

        self.assertEqual(result.reason, StopReason.USER_STOP)

    def test_stop_on_emergency_stop(self) -> None:
        result = SellWorkflowMock(
            make_context(),
            FakeMinPriceSource(base_price=114000, current_prices=[110000]),
            FakeSellSubmitter(),
            stop_context_provider=lambda context: {"emergency_stop_requested": True},
        ).run()

        self.assertEqual(result.reason, StopReason.EMERGENCY_STOP)

    def test_stop_on_simulated_ocr_failure(self) -> None:
        result = SellWorkflowMock(
            make_context(),
            FakeMinPriceSource(base_price=114000, current_prices=[110000]),
            FakeSellSubmitter(),
            stop_context_provider=lambda context: {"ocr_failure": True},
        ).run()

        self.assertEqual(result.reason, StopReason.OCR_FAILURE)

    def test_stop_on_simulated_unknown_ui_state(self) -> None:
        result = SellWorkflowMock(
            make_context(),
            FakeMinPriceSource(base_price=114000, current_prices=[110000]),
            FakeSellSubmitter(),
            stop_context_provider=lambda context: {"unknown_ui_state": True},
        ).run()

        self.assertEqual(result.reason, StopReason.UI_STATE_UNKNOWN)

    def test_submit_failure_is_reported_as_critical_error(self) -> None:
        result = SellWorkflowMock(
            make_context(),
            FakeMinPriceSource(base_price=114000, current_prices=[110000]),
            FakeSellSubmitter(succeeds=False),
        ).run()

        self.assertEqual(result.status, WorkflowState.FAILED)
        self.assertEqual(result.reason, StopReason.CRITICAL_ERROR)
        self.assertIn("returned failure", result.metadata["error"])

    def test_state_transitions_are_recorded(self) -> None:
        result = SellWorkflowMock(
            make_context(),
            FakeMinPriceSource(base_price=114000, current_prices=[110000]),
            FakeSellSubmitter(),
        ).run()

        to_states = [transition["to_state"] for transition in result.state_history]

        self.assertEqual(to_states[0], "WAITING_FOR_RESET_WINDOW")
        self.assertIn("READ_BASE_PRICE", to_states)
        self.assertIn("SUBMIT_ORDER", to_states)
        self.assertEqual(to_states[-1], "SUCCESS")

    def test_result_serializes_to_dict(self) -> None:
        result = SellWorkflowMockResult(
            status=WorkflowState.SUCCESS,
            reason=StopReason.SELL_SUCCESS,
            attempts=2,
            target_price=110000,
            last_price=114000,
            current_price=110000,
            success=True,
            events=["WORKFLOW_SUCCEEDED"],
            state_history=[{"to_state": "SUCCESS"}],
            metadata={"source": "unit"},
        )

        self.assertEqual(
            result.to_dict(),
            {
                "status": "SUCCESS",
                "reason": "SELL_SUCCESS",
                "attempts": 2,
                "target_price": 110000,
                "last_price": 114000,
                "current_price": 110000,
                "success": True,
                "events": ["WORKFLOW_SUCCEEDED"],
                "state_history": [{"to_state": "SUCCESS"}],
                "metadata": {"source": "unit"},
            },
        )

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        original = deepcopy(metadata)

        result = SellWorkflowMock(
            make_context(),
            FakeMinPriceSource(base_price=114000, current_prices=[110000]),
            FakeSellSubmitter(),
            metadata=metadata,
        ).run()
        metadata["source"] = "changed"
        metadata["nested"]["value"] = 99
        result.metadata["nested"]["value"] = 2

        self.assertEqual(original, {"source": "caller", "nested": {"value": 1}})
        self.assertEqual(result.metadata["source"], "caller")
        self.assertEqual(metadata["nested"]["value"], 99)

    def test_no_real_mouse_keyboard_ocr_or_capture_dependencies_are_used(self) -> None:
        import fc_auto.workflow.sell_workflow as module

        source = inspect.getsource(module)

        forbidden_terms = [
            "pyautogui",
            "pynput",
            "keyboard_controller",
            "mouse_controller",
            "ocr_service",
            "paddle",
            "tesseract",
            "screen_capture",
            "template_matcher",
            "popup_detector",
        ]
        for term in forbidden_terms:
            self.assertNotIn(term, source)


if __name__ == "__main__":
    unittest.main()
