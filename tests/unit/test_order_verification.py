from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.ocr.order_verification import OrderVerifier


class OrderVerificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.verifier = OrderVerifier()

    def test_buy_order_verification_succeeds_for_quantity_below_5(self) -> None:
        expected_price = 150000000000000

        for quantity in (1, 2, 3, 4):
            with self.subTest(quantity=quantity):
                row = self.verifier.read_order_row(
                    workflow_type="BUY",
                    raw_price_text="150,000B",
                    quantity=quantity,
                )
                result = self.verifier.verify(
                    workflow_type="BUY",
                    expected_price=expected_price,
                    row=row,
                )
                self.assertTrue(result.success)

    def test_buy_order_verification_fails_for_quantity_5_or_more(self) -> None:
        row = self.verifier.read_order_row(
            workflow_type="BUY",
            raw_price_text="150,000B",
            quantity=5,
        )

        result = self.verifier.verify(
            workflow_type="BUY",
            expected_price=150000000000000,
            row=row,
        )

        self.assertFalse(result.success)
        self.assertIn("not below threshold 5", result.message)

    def test_sell_order_verification_succeeds_for_quantity_below_3(self) -> None:
        expected_price = 110000000000000

        for quantity in (1, 2):
            with self.subTest(quantity=quantity):
                row = self.verifier.read_order_row(
                    workflow_type="SELL",
                    raw_price_text="110,000B",
                    quantity=quantity,
                )
                result = self.verifier.verify(
                    workflow_type="SELL",
                    expected_price=expected_price,
                    row=row,
                )
                self.assertTrue(result.success)

    def test_sell_order_verification_fails_for_quantity_3_or_more(self) -> None:
        row = self.verifier.read_order_row(
            workflow_type="SELL",
            raw_price_text="110,000B",
            quantity=3,
        )

        result = self.verifier.verify(
            workflow_type="SELL",
            expected_price=110000000000000,
            row=row,
        )

        self.assertFalse(result.success)
        self.assertIn("not below threshold 3", result.message)

    def test_price_mismatch_fails_verification(self) -> None:
        row = self.verifier.read_order_row(
            workflow_type="BUY",
            raw_price_text="151,000B",
            quantity=1,
        )

        result = self.verifier.verify(
            workflow_type="BUY",
            expected_price=150000000000000,
            row=row,
        )

        self.assertFalse(result.success)
        self.assertIn("price mismatch", result.message)

    def test_result_serialization_is_stable(self) -> None:
        row = self.verifier.read_order_row(
            workflow_type="SELL",
            raw_price_text="110,000B",
            quantity=1,
        )
        result = self.verifier.verify(
            workflow_type="SELL",
            expected_price=110000000000000,
            row=row,
        )

        self.assertEqual(result.to_dict()["row_role"], "first")
        self.assertEqual(result.to_dict()["region_id"], "S08")

    def test_source_safety_has_no_real_ocr_capture_or_automation_dependencies(self) -> None:
        source = Path("src/fc_auto/ocr/order_verification.py").read_text(encoding="utf-8")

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
