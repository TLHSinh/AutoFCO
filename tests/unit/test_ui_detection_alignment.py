from pathlib import Path
import inspect
import tempfile
import unittest

from PIL import Image

from fc_auto.safety.region_guard import SafeRegion
from fc_auto.vision import ui_detection_alignment as alignment_module
from fc_auto.vision.ui_detection_alignment import UiDetectionAlignmentChecker
from fc_auto.vision.ui_detector_scope import UiDetectionTarget, detection_target_by_id


class UiDetectionAlignmentTests(unittest.TestCase):
    def test_alignment_ok_when_template_fits_primary_region(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=2, height=2)
            checker = UiDetectionAlignmentChecker(template_base_dir=template_dir)

            report = checker.check(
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

        self.assertEqual("ok", report.results[0].status)
        self.assertEqual("R01", report.results[0].recommended_region_id)

    def test_fallback_recommended_when_primary_is_too_small(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=3, height=3)
            checker = UiDetectionAlignmentChecker(template_base_dir=template_dir)

            report = checker.check(
                {
                    "R04": SafeRegion("R04", 0, 0, 2, 2),
                    "R01": SafeRegion("R01", 0, 0, 5, 5),
                },
                targets=(
                    UiDetectionTarget(
                        "target",
                        "control",
                        ("button.png",),
                        ("R04",),
                        ("R01",),
                    ),
                ),
            )

        self.assertEqual("fallback_recommended", report.results[0].status)
        self.assertEqual("R01", report.results[0].recommended_region_id)
        self.assertEqual("R01", report.results[0].fallback_region_id)

    def test_blocked_when_template_is_larger_than_primary_and_no_fallback_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=3, height=3)
            checker = UiDetectionAlignmentChecker(template_base_dir=template_dir)

            report = checker.check(
                {"R04": SafeRegion("R04", 0, 0, 2, 2)},
                targets=(
                    UiDetectionTarget(
                        "target",
                        "control",
                        ("button.png",),
                        ("R04",),
                    ),
                ),
            )

        self.assertEqual("blocked", report.results[0].status)
        self.assertIn("no fallback", report.results[0].message)

    def test_blocked_when_fallback_is_still_too_small(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=5, height=5)
            checker = UiDetectionAlignmentChecker(template_base_dir=template_dir)

            report = checker.check(
                {
                    "B05": SafeRegion("B05", 0, 0, 2, 2),
                    "B01": SafeRegion("B01", 0, 0, 4, 4),
                },
                targets=(
                    UiDetectionTarget(
                        "target",
                        "control",
                        ("button.png",),
                        ("B05",),
                        ("B01",),
                    ),
                ),
            )

        self.assertEqual("blocked", report.results[0].status)
        self.assertIn("no configured fallback", report.results[0].message)

    def test_open_button_scope_can_use_r01_fallback(self) -> None:
        target = detection_target_by_id("buy_open_button")

        self.assertEqual(("R01",), target.fallback_region_ids)

    def test_confirm_and_cancel_buttons_can_use_parent_window_fallbacks(self) -> None:
        self.assertEqual(("B01",), detection_target_by_id("buy_confirm_button").fallback_region_ids)
        self.assertEqual(("B01",), detection_target_by_id("buy_cancel_button").fallback_region_ids)
        self.assertEqual(("S01",), detection_target_by_id("sell_confirm_button").fallback_region_ids)
        self.assertEqual(("S01",), detection_target_by_id("sell_cancel_button").fallback_region_ids)

    def test_window_templates_use_window_regions_directly(self) -> None:
        self.assertEqual(("B01",), detection_target_by_id("buy_window").search_region_ids)
        self.assertEqual((), detection_target_by_id("buy_window").fallback_region_ids)
        self.assertEqual(("S01",), detection_target_by_id("sell_window").search_region_ids)
        self.assertEqual((), detection_target_by_id("sell_window").fallback_region_ids)

    def test_report_to_dict_is_stable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_dir = Path(tmp_dir)
            _write_png(template_dir / "button.png", width=2, height=2)
            checker = UiDetectionAlignmentChecker(template_base_dir=template_dir)
            report = checker.check(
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
        self.assertEqual(
            {"ready_for_diagnostics", "diagnostic_budget", "status_counts", "results"},
            set(data),
        )
        self.assertEqual("target", data["results"][0]["target_id"])
        self.assertEqual("ok", data["results"][0]["status"])

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = inspect.getsource(alignment_module)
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


def _write_png(path: Path, *, width: int, height: int) -> None:
    image = Image.new("L", (width, height), 255)
    image.save(path)


if __name__ == "__main__":
    unittest.main()
