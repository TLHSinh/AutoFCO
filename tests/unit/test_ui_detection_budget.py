from pathlib import Path
import inspect
import tempfile
import unittest

from PIL import Image

from fc_auto.safety.region_guard import SafeRegion
from fc_auto.vision import ui_detection_budget as budget_module
from fc_auto.vision.ui_detection_budget import UiDetectionBudgetChecker
from fc_auto.vision.ui_detector_scope import UiDetectionTarget


class UiDetectionBudgetTests(unittest.TestCase):
    def test_budget_result_within_budget_for_small_search_region(self) -> None:
        result = _single_result(template_size=2, region_size=4, budget_limit=20)

        self.assertEqual("within_budget", result.budget_status)
        self.assertEqual(9, result.estimated_cost)
        self.assertFalse(result.should_skip)

    def test_budget_result_near_budget_when_close_to_limit(self) -> None:
        result = _single_result(template_size=1, region_size=5, budget_limit=30)

        self.assertEqual("near_budget", result.budget_status)
        self.assertEqual(25, result.estimated_cost)

    def test_budget_result_over_budget_when_cost_exceeds_limit(self) -> None:
        result = _single_result(template_size=1, region_size=6, budget_limit=20)

        self.assertEqual("over_budget", result.budget_status)
        self.assertEqual(36, result.estimated_cost)
        self.assertFalse(result.should_skip)

    def test_budget_result_can_mark_over_budget_search_as_skipped(self) -> None:
        result = _single_result(
            template_size=1,
            region_size=6,
            budget_limit=20,
            skip_over_budget=True,
        )

        self.assertEqual("skipped_by_budget", result.budget_status)
        self.assertTrue(result.should_skip)

    def test_review_needed_for_large_window_search(self) -> None:
        result = _single_result(
            target_id="buy_window",
            template_size=1,
            region_size=6,
            budget_limit=20,
        )

        self.assertEqual("review_needed", result.budget_status)
        self.assertIn("Large window search", result.recommendation)

    def test_selected_fallback_region_cost_is_used_when_fallback_is_recommended(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=3, height=3)
            checker = UiDetectionBudgetChecker(
                template_base_dir=template_dir,
                budget_limit=20,
            )

            report = checker.check(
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

        target_result = next(result for result in report.results if result.target_id == "buy_open_button")
        self.assertEqual("R01", target_result.selected_region_id)
        self.assertEqual(9, target_result.estimated_cost)
        self.assertEqual("within_budget", target_result.budget_status)

    def test_budget_result_to_dict_is_stable(self) -> None:
        result = _single_result(template_size=2, region_size=4, budget_limit=20)
        data = result.to_dict()

        self.assertEqual(
            {
                "target_id",
                "template_filename",
                "template_width",
                "template_height",
                "selected_region_id",
                "selected_region_width",
                "selected_region_height",
                "estimated_cost",
                "budget_limit",
                "budget_status",
                "recommendation",
                "should_skip",
                "alignment_status",
                "metadata",
            },
            set(data),
        )
        self.assertEqual("within_budget", data["budget_status"])

    def test_budget_report_to_dict_is_stable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=2, height=2)
            report = UiDetectionBudgetChecker(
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
        self.assertEqual({"budget_limit", "near_budget_ratio", "status_counts", "results"}, set(data))
        self.assertIn("within_budget", data["status_counts"])

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = inspect.getsource(budget_module)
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
    template_size: int,
    region_size: int,
    budget_limit: int,
    skip_over_budget: bool = False,
):
    with tempfile.TemporaryDirectory() as tmp_dir:
        template_dir = Path(tmp_dir)
        _write_png(template_dir / "button.png", width=template_size, height=template_size)
        checker = UiDetectionBudgetChecker(
            template_base_dir=template_dir,
            budget_limit=budget_limit,
            skip_over_budget=skip_over_budget,
        )
        report = checker.check(
            {"R01": SafeRegion("R01", 0, 0, region_size, region_size)},
            targets=(
                UiDetectionTarget(
                    target_id,
                    "state" if target_id.endswith("_window") else "control",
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
