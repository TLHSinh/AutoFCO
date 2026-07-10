from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import unittest

from fc_auto.workflow.mock_readiness import MockCompletionReadinessChecker


class MockReadinessTests(unittest.TestCase):
    def test_mock_readiness_report_success(self) -> None:
        report = MockCompletionReadinessChecker().check()

        self.assertTrue(report.ready)
        self.assertEqual(report.contracts_status, "ready")
        self.assertEqual(report.reset_service_status, "ready")
        self.assertEqual(report.buy_e2e_status, "passed")
        self.assertEqual(report.sell_e2e_status, "passed")
        self.assertEqual(report.failure_scenarios_status, "represented")
        self.assertIn("supplied-image OCR calibration", report.next_phase)

    def test_readiness_report_serialization_is_stable(self) -> None:
        data = MockCompletionReadinessChecker().check().to_dict()

        self.assertTrue(data["ready"])
        self.assertEqual(data["results"]["buy_success"]["stop_reason"], "BUY_SUCCESS")
        self.assertIn("buy_no_reset", data["results"]["failure_scenarios"])

    def test_check_mock_readiness_script_runs(self) -> None:
        completed = subprocess.run(
            [sys.executable, "scripts/check_mock_readiness.py"],
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("Mock Completion Readiness", completed.stdout)
        self.assertIn("Readiness: READY", completed.stdout)

    def test_source_safety_has_no_real_ocr_capture_or_automation_dependencies(self) -> None:
        for relative_path in (
            "src/fc_auto/workflow/mock_readiness.py",
            "scripts/check_mock_readiness.py",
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
