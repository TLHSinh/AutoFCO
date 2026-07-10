from __future__ import annotations

import unittest

from fc_auto.ocr.order_verification import OrderVerifier
from fc_auto.ocr.read_contracts import OcrReadContractRegistry
from fc_auto.workflow.reset_detection import ResetDetectionService


class WorkflowOcrContractIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = OcrReadContractRegistry()
        self.verifier = OrderVerifier(self.registry)
        self.reset_detector = ResetDetectionService()

    def test_buy_contract_reset_and_order_verification_flow(self) -> None:
        last = self.registry.parse_supplied_text("buy.max_price", "140,000B")
        current = self.registry.parse_supplied_text("buy.max_price", "150,000B")
        reset = self.reset_detector.detect(
            workflow_type="BUY",
            last_price=last.price,
            current_price=current.price,
        )
        price_input = self.registry.verify_price_input(
            "buy.price_input",
            "150,000B",
            expected_price=current.price,
            workflow_type="BUY",
        )
        row = self.verifier.read_order_row(
            workflow_type="BUY",
            raw_price_text="150,000B",
            quantity=1,
        )
        verification = self.verifier.verify(
            workflow_type="BUY",
            expected_price=current.price,
            row=row,
        )

        self.assertTrue(reset.reset_detected)
        self.assertTrue(price_input.success)
        self.assertTrue(verification.success)
        self.assertEqual(verification.region_id, "B08")

    def test_sell_contract_reset_and_order_verification_flow(self) -> None:
        last = self.registry.parse_supplied_text("sell.min_price", "114,000B")
        current = self.registry.parse_supplied_text("sell.min_price", "110,000B")
        reset = self.reset_detector.detect(
            workflow_type="SELL",
            last_price=last.price,
            current_price=current.price,
        )
        price_input = self.registry.verify_price_input(
            "sell.price_input",
            "110,000B",
            expected_price=current.price,
            workflow_type="SELL",
        )
        row = self.verifier.read_order_row(
            workflow_type="SELL",
            raw_price_text="110,000B",
            quantity=1,
        )
        verification = self.verifier.verify(
            workflow_type="SELL",
            expected_price=current.price,
            row=row,
        )

        self.assertTrue(reset.reset_detected)
        self.assertTrue(price_input.success)
        self.assertTrue(verification.success)
        self.assertEqual(verification.region_id, "S08")


if __name__ == "__main__":
    unittest.main()
