from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.workflow.mock_data_provider import (
    buy_success_scenario,
    invalid_price_text_scenario,
    no_reset_scenario,
    order_price_mismatch_scenario,
    price_input_mismatch_scenario,
    quantity_threshold_failure_scenario,
    sell_success_scenario,
)
from fc_auto.workflow.mock_scenario_runner import MockWorkflowScenarioRunner


class MockScenarioRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = MockWorkflowScenarioRunner()

    def test_mock_buy_e2e_success(self) -> None:
        result = self.runner.run(buy_success_scenario())

        self.assertTrue(result.success)
        self.assertEqual(result.stop_reason, "BUY_SUCCESS")
        self.assertEqual(result.attempts, 3)
        self.assertTrue(result.reset_detected)
        self.assertEqual(result.last_price, 140000000000000)
        self.assertEqual(result.current_price, 150000000000000)
        self.assertEqual(result.placed_price, 150000000000000)
        self.assertTrue(result.verification_result.success)
        self.assertIn("manual_favorite_page_precondition", result.trace)
        self.assertIn("price_unchanged_cancel_and_reopen_trace_only", result.trace)
        self.assertIn("confirm_buy_trace_only", result.trace)

    def test_mock_sell_e2e_success(self) -> None:
        result = self.runner.run(sell_success_scenario())

        self.assertTrue(result.success)
        self.assertEqual(result.stop_reason, "SELL_SUCCESS")
        self.assertEqual(result.attempts, 3)
        self.assertEqual(result.last_price, 114000000000000)
        self.assertEqual(result.current_price, 110000000000000)
        self.assertIn("confirm_sell_trace_only", result.trace)

    def test_mock_buy_no_reset_failure(self) -> None:
        result = self.runner.run(no_reset_scenario("BUY"))

        self.assertFalse(result.success)
        self.assertEqual(result.stop_reason, "NO_RESET_DETECTED")
        self.assertEqual(result.attempts, 3)

    def test_mock_sell_no_reset_failure(self) -> None:
        result = self.runner.run(no_reset_scenario("SELL"))

        self.assertFalse(result.success)
        self.assertEqual(result.stop_reason, "NO_RESET_DETECTED")

    def test_mock_price_input_mismatch_failure(self) -> None:
        result = self.runner.run(price_input_mismatch_scenario("BUY"))

        self.assertFalse(result.success)
        self.assertEqual(result.stop_reason, "PRICE_INPUT_MISMATCH")
        self.assertFalse(result.price_input_verification.success)

    def test_mock_order_price_mismatch_failure(self) -> None:
        result = self.runner.run(order_price_mismatch_scenario("BUY"))

        self.assertFalse(result.success)
        self.assertEqual(result.stop_reason, "ORDER_VERIFICATION_FAILED")
        self.assertIn("price mismatch", result.verification_result.message)

    def test_mock_quantity_threshold_failure(self) -> None:
        result = self.runner.run(quantity_threshold_failure_scenario("SELL"))

        self.assertFalse(result.success)
        self.assertEqual(result.stop_reason, "ORDER_VERIFICATION_FAILED")
        self.assertIn("not below threshold 3", result.verification_result.message)

    def test_mock_invalid_price_failure(self) -> None:
        result = self.runner.run(invalid_price_text_scenario("BUY"))

        self.assertFalse(result.success)
        self.assertEqual(result.stop_reason, "INVALID_PRICE_READ")
        self.assertIn("invalid_base_price_read", result.trace)

    def test_result_serialization_is_stable(self) -> None:
        data = self.runner.run(buy_success_scenario()).to_dict()

        self.assertEqual(data["workflow_type"], "BUY")
        self.assertEqual(data["stop_reason"], "BUY_SUCCESS")
        self.assertEqual(data["verification_result"]["region_id"], "B08")
        self.assertEqual(data["price_input_verification"]["region_id"], "B03")

    def test_source_safety_has_no_real_ocr_capture_or_automation_dependencies(self) -> None:
        source = Path("src/fc_auto/workflow/mock_scenario_runner.py").read_text(encoding="utf-8")

        forbidden = (
            "paddleocr",
            "pytesseract",
            "OcrService",
            "ImageFrame",
            "mss",
            "pyautogui",
            "pynput",
            "ActionExecutor",
            "TemplateMatcher",
            "PopupDetector",
        )
        for token in forbidden:
            self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
