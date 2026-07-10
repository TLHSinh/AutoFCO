from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.workflow.reset_detection import ResetDetectionService


class ResetDetectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.detector = ResetDetectionService()

    def test_unchanged_when_current_equals_last(self) -> None:
        result = self.detector.detect(workflow_type="BUY", last_price=10, current_price=10)

        self.assertTrue(result.unchanged)
        self.assertFalse(result.reset_detected)
        self.assertFalse(result.invalid_read)

    def test_reset_detected_when_current_differs_from_last(self) -> None:
        result = self.detector.detect(workflow_type="SELL", last_price=10, current_price=9)

        self.assertTrue(result.reset_detected)
        self.assertFalse(result.unchanged)
        self.assertFalse(result.invalid_read)

    def test_invalid_read_when_price_is_missing(self) -> None:
        result = self.detector.detect(workflow_type="BUY", last_price=None, current_price=10)

        self.assertTrue(result.invalid_read)
        self.assertFalse(result.reset_detected)
        self.assertIn("requires parsed", result.message)

    def test_serialization_is_stable(self) -> None:
        result = self.detector.detect(
            workflow_type="SELL",
            last_price=114,
            current_price=110,
            metadata={"attempt": 1},
        )

        self.assertEqual(
            result.to_dict(),
            {
                "workflow_type": "SELL",
                "last_price": 114,
                "current_price": 110,
                "reset_detected": True,
                "unchanged": False,
                "invalid_read": False,
                "message": "Price changed; reset detected.",
                "metadata": {"attempt": 1},
            },
        )

    def test_source_safety_has_no_real_ocr_capture_or_automation_dependencies(self) -> None:
        source = Path("src/fc_auto/workflow/reset_detection.py").read_text(encoding="utf-8")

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
