from pathlib import Path
import inspect
import tempfile
import unittest

from PIL import Image

from fc_auto.safety.region_guard import SafeRegion
from fc_auto.vision import ui_detection_roi as roi_module
from fc_auto.vision.ui_detection_roi import (
    AUTOMATION_READY_ROI,
    DIAGNOSTIC_ONLY_ROI,
    FALLBACK_ROI_REQUIRED,
    NEEDS_MANUAL_REVIEW,
    UiDetectionRoiChecker,
)
from fc_auto.vision.ui_detector_scope import FUTURE_POPUP_TARGETS, UiDetectionTarget


class UiDetectionRoiTests(unittest.TestCase):
    def test_roi_result_automation_ready_for_within_budget_aligned_target(self) -> None:
        result = _single_result(template_size=2, region_size=4, budget_limit=20)

        self.assertEqual(AUTOMATION_READY_ROI, result.roi_status)
        self.assertTrue(result.automation_ready)
        self.assertEqual("R01", result.selected_region_id)

    def test_roi_result_diagnostic_only_for_skipped_by_budget_target(self) -> None:
        result = _single_result(template_size=1, region_size=6, budget_limit=20)

        self.assertEqual(DIAGNOSTIC_ONLY_ROI, result.roi_status)
        self.assertFalse(result.automation_ready)
        self.assertEqual("skipped_by_budget", result.budget_status)

    def test_roi_result_needs_manual_review_for_large_window_search(self) -> None:
        result = _single_result(
            target_id="buy_window",
            target_type="state",
            template_size=1,
            region_size=6,
            budget_limit=20,
        )

        self.assertEqual(NEEDS_MANUAL_REVIEW, result.roi_status)
        self.assertFalse(result.automation_ready)
        self.assertEqual("review_needed", result.budget_status)

    def test_fallback_region_target_gets_explicit_fallback_recommendation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=3, height=3)
            report = UiDetectionRoiChecker(
                template_base_dir=template_dir,
                budget_limit=20,
            ).check(
                {
                    "R04": SafeRegion("R04", 0, 0, 2, 2),
                    "R01": SafeRegion("R01", 0, 0, 5, 5),
                },
                targets=(
                    UiDetectionTarget(
                        "buy_open_button",
                        "control",
                        ("button.png",),
                        ("R04",),
                        ("R01",),
                    ),
                ),
            )

        result = report.results[0]
        self.assertEqual(FALLBACK_ROI_REQUIRED, result.roi_status)
        self.assertFalse(result.automation_ready)
        self.assertEqual("R01", result.selected_region_id)
        self.assertEqual("R01", result.fallback_region_id)
        self.assertIn("Fallback region", result.recommendation)

    def test_accepted_fallback_can_be_marked_automation_ready_when_budget_allows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=3, height=3)
            report = UiDetectionRoiChecker(
                template_base_dir=template_dir,
                budget_limit=20,
                accepted_fallback_target_ids=("buy_open_button",),
            ).check(
                {
                    "R04": SafeRegion("R04", 0, 0, 2, 2),
                    "R01": SafeRegion("R01", 0, 0, 5, 5),
                },
                targets=(
                    UiDetectionTarget(
                        "buy_open_button",
                        "control",
                        ("button.png",),
                        ("R04",),
                        ("R01",),
                    ),
                ),
            )

        self.assertEqual(AUTOMATION_READY_ROI, report.results[0].roi_status)
        self.assertTrue(report.results[0].automation_ready)

    def test_popup_targets_remain_out_of_scope(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=2, height=2)
            report = UiDetectionRoiChecker(
                template_base_dir=template_dir,
                budget_limit=20,
            ).check(
                {"R01": SafeRegion("R01", 0, 0, 4, 4)},
                targets=(
                    UiDetectionTarget(
                        "target",
                        "control",
                        ("button.png",),
                        ("R01",),
                    ),
                ),
            )

        self.assertFalse(any(result.target_id in FUTURE_POPUP_TARGETS for result in report.results))

    def test_result_to_dict_is_stable(self) -> None:
        result = _single_result(template_size=2, region_size=4, budget_limit=20)
        data = result.to_dict()

        self.assertEqual(
            {
                "target_id",
                "template_filename",
                "primary_region_id",
                "selected_region_id",
                "fallback_region_id",
                "budget_status",
                "alignment_status",
                "roi_status",
                "recommendation",
                "automation_ready",
                "message",
                "metadata",
            },
            set(data),
        )
        self.assertEqual(AUTOMATION_READY_ROI, data["roi_status"])

    def test_report_to_dict_is_stable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=2, height=2)
            report = UiDetectionRoiChecker(
                template_base_dir=template_dir,
                budget_limit=20,
            ).check(
                {"R01": SafeRegion("R01", 0, 0, 4, 4)},
                targets=(
                    UiDetectionTarget(
                        "target",
                        "control",
                        ("button.png",),
                        ("R01",),
                    ),
                ),
            )

        data = report.to_dict()
        self.assertEqual({"automation_ready", "status_counts", "results"}, set(data))
        self.assertTrue(data["automation_ready"])
        self.assertIn(AUTOMATION_READY_ROI, data["status_counts"])

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = inspect.getsource(roi_module)
        for forbidden in (
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "ActionExecutor",
            "popup_detector",
            "ReadProcessMemory",
            "CreateRemoteThread",
            "socket",
            "subprocess",
            "ctypes",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)


def _single_result(
    *,
    target_id: str = "target",
    target_type: str = "control",
    template_size: int,
    region_size: int,
    budget_limit: int,
):
    with tempfile.TemporaryDirectory() as tmp_dir:
        template_dir = Path(tmp_dir)
        _write_png(template_dir / "button.png", width=template_size, height=template_size)
        report = UiDetectionRoiChecker(
            template_base_dir=template_dir,
            budget_limit=budget_limit,
        ).check(
            {"R01": SafeRegion("R01", 0, 0, region_size, region_size)},
            targets=(
                UiDetectionTarget(
                    target_id,
                    target_type,
                    ("button.png",),
                    ("R01",),
                ),
            ),
        )
    return report.results[0]


def _write_png(path: Path, *, width: int, height: int) -> None:
    image = Image.new("L", (width, height), 255)
    image.save(path)


if __name__ == "__main__":
    unittest.main()
