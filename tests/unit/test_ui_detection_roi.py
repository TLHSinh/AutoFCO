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
    EXPANDED_ROI_READY,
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
            _write_png(template_dir / "button.png", width=45, height=45)
            report = UiDetectionRoiChecker(
                template_base_dir=template_dir,
                budget_limit=100,
            ).check(
                {
                    "R04": SafeRegion("R04", 24, 24, 2, 2),
                    "R01": SafeRegion("R01", 0, 0, 50, 50),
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

    def test_expanded_roi_grows_primary_region_by_pixel_padding(self) -> None:
        result = _expanded_result(
            primary_size=(10, 10),
            template_size=(30, 30),
            parent_size=(100, 100),
            pixel_padding=20,
            ratio=0.0,
            budget_limit=1_000,
        )

        self.assertEqual(EXPANDED_ROI_READY, result.roi_status)
        self.assertIsNotNone(result.expanded_roi)
        self.assertEqual(50, result.expanded_roi.width)
        self.assertEqual(50, result.expanded_roi.height)
        self.assertTrue(result.expanded_roi.template_fits)

    def test_expanded_roi_grows_primary_region_by_ratio_padding(self) -> None:
        result = _expanded_result(
            primary_size=(100, 50),
            template_size=(120, 60),
            parent_size=(200, 200),
            pixel_padding=5,
            ratio=0.20,
            budget_limit=5_000,
        )

        self.assertEqual(EXPANDED_ROI_READY, result.roi_status)
        self.assertEqual(20, result.expanded_roi.effective_padding_x)
        self.assertEqual(10, result.expanded_roi.effective_padding_y)
        self.assertEqual(140, result.expanded_roi.width)
        self.assertEqual(70, result.expanded_roi.height)

    def test_expanded_roi_is_clamped_to_parent_region(self) -> None:
        result = _expanded_result(
            primary_size=(40, 40),
            template_size=(60, 60),
            parent_size=(70, 70),
            primary_xy=(20, 20),
            pixel_padding=30,
            ratio=0.0,
            budget_limit=5_000,
        )

        self.assertEqual(EXPANDED_ROI_READY, result.roi_status)
        self.assertTrue(result.expanded_roi.parent_clamped)
        self.assertEqual(70, result.expanded_roi.width)
        self.assertEqual(70, result.expanded_roi.height)

    def test_template_larger_than_expanded_roi_but_fitting_parent_remains_diagnostic_only(self) -> None:
        result = _expanded_result(
            primary_size=(20, 20),
            template_size=(120, 120),
            parent_size=(200, 200),
            pixel_padding=10,
            ratio=0.0,
            budget_limit=5_000,
        )

        self.assertEqual(DIAGNOSTIC_ONLY_ROI, result.roi_status)
        self.assertFalse(result.automation_ready)
        self.assertFalse(result.expanded_roi.template_fits)

    def test_no_parent_region_expansion_stays_local_and_never_global(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=25, height=25)
            report = UiDetectionRoiChecker(
                template_base_dir=template_dir,
                budget_limit=2_000,
                expansion_pixel_padding=10,
                expansion_ratio=0.0,
            ).check(
                {"R04": SafeRegion("R04", 50, 60, 10, 10)},
                targets=(
                    UiDetectionTarget(
                        "target",
                        "control",
                        ("button.png",),
                        ("R04",),
                    ),
                ),
            )

        result = report.results[0]
        self.assertEqual("not_ready", result.roi_status)
        self.assertEqual(40, result.expanded_roi.x)
        self.assertEqual(50, result.expanded_roi.y)
        self.assertEqual(30, result.expanded_roi.width)
        self.assertEqual(30, result.expanded_roi.height)
        self.assertIsNone(result.expanded_roi.parent_region_id)

    def test_window_templates_remain_review_needed_when_large(self) -> None:
        result = _single_result(
            target_id="buy_window",
            target_type="state",
            template_size=1,
            region_size=6,
            budget_limit=20,
        )

        self.assertEqual(NEEDS_MANUAL_REVIEW, result.roi_status)
        self.assertFalse(result.automation_ready)

    def test_accepted_fallback_can_be_marked_automation_ready_when_budget_allows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=45, height=45)
            report = UiDetectionRoiChecker(
                template_base_dir=template_dir,
                budget_limit=100,
                accepted_fallback_target_ids=("buy_open_button",),
            ).check(
                {
                    "R04": SafeRegion("R04", 24, 24, 2, 2),
                    "R01": SafeRegion("R01", 0, 0, 50, 50),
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
                "expanded_roi",
                "metadata",
            },
            set(data),
        )
        self.assertEqual(AUTOMATION_READY_ROI, data["roi_status"])
        self.assertIsNotNone(data["expanded_roi"])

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


def _expanded_result(
    *,
    primary_size: tuple[int, int],
    template_size: tuple[int, int],
    parent_size: tuple[int, int],
    primary_xy: tuple[int, int] = (40, 40),
    pixel_padding: int,
    ratio: float,
    budget_limit: int,
):
    with tempfile.TemporaryDirectory() as tmp_dir:
        template_dir = Path(tmp_dir)
        _write_png(template_dir / "button.png", width=template_size[0], height=template_size[1])
        report = UiDetectionRoiChecker(
            template_base_dir=template_dir,
            budget_limit=budget_limit,
            expansion_pixel_padding=pixel_padding,
            expansion_ratio=ratio,
        ).check(
            {
                "R04": SafeRegion("R04", primary_xy[0], primary_xy[1], primary_size[0], primary_size[1]),
                "R01": SafeRegion("R01", 0, 0, parent_size[0], parent_size[1]),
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
    return report.results[0]


def _write_png(path: Path, *, width: int, height: int) -> None:
    image = Image.new("L", (width, height), 255)
    image.save(path)


if __name__ == "__main__":
    unittest.main()
