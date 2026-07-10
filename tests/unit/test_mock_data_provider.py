from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.domain.errors import MockScenarioError
from fc_auto.workflow.mock_data_provider import (
    FakeOcrDataScenarioProvider,
    buy_success_scenario,
    invalid_price_text_scenario,
    no_reset_scenario,
    order_price_mismatch_scenario,
    price_input_mismatch_scenario,
    quantity_threshold_failure_scenario,
    sell_success_scenario,
)


class MockDataProviderTests(unittest.TestCase):
    def test_buy_success_sequence(self) -> None:
        provider = FakeOcrDataScenarioProvider(buy_success_scenario())

        self.assertEqual(provider.read_base_price_text(), "140,000B")
        self.assertEqual(provider.read_current_price_text(), "140,000B")
        self.assertEqual(provider.read_current_price_text(), "140,000B")
        self.assertEqual(provider.read_current_price_text(), "150,000B")
        self.assertEqual(provider.read_price_input_text(), "150,000B")
        self.assertEqual(provider.read_order_row_price_text(), "150,000B")
        self.assertEqual(provider.read_order_row_quantity(), 1)

    def test_sell_success_sequence(self) -> None:
        provider = FakeOcrDataScenarioProvider(sell_success_scenario())

        self.assertEqual(provider.read_base_price_text(), "114,000B")
        self.assertEqual(provider.read_current_price_text(), "114,000B")
        self.assertEqual(provider.read_current_price_text(), "114,000B")
        self.assertEqual(provider.read_current_price_text(), "110,000B")
        self.assertEqual(provider.read_price_input_text(), "110,000B")

    def test_failure_scenarios_are_represented(self) -> None:
        scenarios = (
            no_reset_scenario("BUY"),
            no_reset_scenario("SELL"),
            price_input_mismatch_scenario("BUY"),
            order_price_mismatch_scenario("BUY"),
            quantity_threshold_failure_scenario("SELL"),
            invalid_price_text_scenario("BUY"),
        )

        self.assertEqual(len(scenarios), 6)
        self.assertEqual(scenarios[0].workflow_type, "BUY")
        self.assertEqual(scenarios[-1].base_price_text, "not a price")

    def test_exhausted_current_sequence_raises_clear_error(self) -> None:
        provider = FakeOcrDataScenarioProvider(no_reset_scenario("BUY"))
        provider.read_current_price_text()
        provider.read_current_price_text()
        provider.read_current_price_text()

        with self.assertRaisesRegex(MockScenarioError, "No more fake current price"):
            provider.read_current_price_text()

    def test_scenario_serialization_is_stable(self) -> None:
        data = buy_success_scenario().to_dict()

        self.assertEqual(data["name"], "buy_success")
        self.assertEqual(data["workflow_type"], "BUY")
        self.assertEqual(data["current_price_texts"][-1], "150,000B")

    def test_source_safety_has_no_real_ocr_capture_or_automation_dependencies(self) -> None:
        source = Path("src/fc_auto/workflow/mock_data_provider.py").read_text(encoding="utf-8")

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
