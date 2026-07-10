from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.workflow.mock_data_provider import (
    buy_success_scenario,
    order_price_mismatch_scenario,
    sell_success_scenario,
)
from fc_auto.workflow.mock_scenario_runner import MockWorkflowScenarioRunner


class MockWorkflowE2eTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = MockWorkflowScenarioRunner()

    def test_buy_success_e2e_uses_fake_data_only(self) -> None:
        result = self.runner.run(buy_success_scenario())

        self.assertTrue(result.success)
        self.assertEqual(result.stop_reason, "BUY_SUCCESS")
        self.assertEqual(result.verification_result.region_id, "B08")
        self.assertEqual(result.price_input_verification.region_id, "B03")
        self.assertTrue(result.metadata["mock_only"])
        self.assertTrue(result.metadata["no_action_execution"])

    def test_sell_success_e2e_uses_fake_data_only(self) -> None:
        result = self.runner.run(sell_success_scenario())

        self.assertTrue(result.success)
        self.assertEqual(result.stop_reason, "SELL_SUCCESS")
        self.assertEqual(result.verification_result.region_id, "S08")
        self.assertEqual(result.price_input_verification.region_id, "S03")
        self.assertTrue(result.metadata["mock_only"])

    def test_failure_scenario_stops_without_execution(self) -> None:
        result = self.runner.run(order_price_mismatch_scenario("BUY"))

        self.assertFalse(result.success)
        self.assertEqual(result.stop_reason, "ORDER_VERIFICATION_FAILED")
        self.assertTrue(result.metadata["no_action_execution"])

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        for relative_path in (
            "src/fc_auto/ocr/read_contracts.py",
            "src/fc_auto/ocr/order_verification.py",
            "src/fc_auto/workflow/reset_detection.py",
            "src/fc_auto/workflow/mock_data_provider.py",
            "src/fc_auto/workflow/mock_scenario_runner.py",
            "src/fc_auto/workflow/mock_readiness.py",
        ):
            source = Path(relative_path).read_text(encoding="utf-8")
            with self.subTest(path=relative_path):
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
