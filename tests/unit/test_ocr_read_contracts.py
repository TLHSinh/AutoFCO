from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.ocr.read_contracts import OcrReadContractRegistry


class OcrReadContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = OcrReadContractRegistry()

    def test_contract_mapping_uses_official_regions(self) -> None:
        expected = {
            "buy.max_price": "B02",
            "buy.price_input": "B03",
            "buy.order_table_last_row": "B08",
            "sell.min_price": "S02",
            "sell.price_input": "S03",
            "sell.order_table_first_row": "S08",
        }

        for key, region_id in expected.items():
            with self.subTest(key=key):
                self.assertEqual(self.registry.get(key).region_id, region_id)

    def test_price_parsing_contract_for_buy_and_sell(self) -> None:
        buy = self.registry.parse_supplied_text("buy.max_price", "Gia toi da 140,000B")
        sell = self.registry.parse_supplied_text("sell.min_price", "Gia toi thieu 114,000B")

        self.assertTrue(buy.ok)
        self.assertTrue(sell.ok)
        self.assertEqual(buy.price, 140000000000000)
        self.assertEqual(sell.price, 114000000000000)

    def test_invalid_price_text_returns_error_result(self) -> None:
        result = self.registry.parse_supplied_text("buy.max_price", "abc")

        self.assertFalse(result.ok)
        self.assertIsNone(result.price)
        self.assertIn("does not contain", result.read_result.error)

    def test_price_input_verification_success_and_failure(self) -> None:
        ok = self.registry.verify_price_input(
            "buy.price_input",
            "150,000B",
            expected_price=150000000000000,
            workflow_type="BUY",
        )
        mismatch = self.registry.verify_price_input(
            "sell.price_input",
            "111,000B",
            expected_price=110000000000000,
            workflow_type="SELL",
        )

        self.assertTrue(ok.success)
        self.assertFalse(mismatch.success)
        self.assertIn("mismatch", mismatch.message)

    def test_registry_serialization_is_stable(self) -> None:
        data = self.registry.to_dict()

        self.assertEqual(data["buy.max_price"]["region_id"], "B02")
        self.assertEqual(data["sell.order_table_first_row"]["semantic_action"], "sell.verify_order_table_first_row")

    def test_source_safety_has_no_real_ocr_capture_or_automation_dependencies(self) -> None:
        source = Path("src/fc_auto/ocr/read_contracts.py").read_text(encoding="utf-8")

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
