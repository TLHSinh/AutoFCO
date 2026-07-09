from pathlib import Path
import inspect
import unittest

from fc_auto.assets import annotated_screenshot_registry as registry_module
from fc_auto.assets.annotated_screenshot_registry import AnnotatedScreenshotRegistry


class AnnotatedScreenshotAssetsIntegrationTests(unittest.TestCase):
    def test_project_annotated_asset_paths_validate_read_only_when_present(self) -> None:
        registry = AnnotatedScreenshotRegistry()
        before_stats = {
            report.expected_path: Path(report.expected_path).stat().st_mtime_ns
            for report in registry.validate()
            if Path(report.expected_path).exists()
        }

        reports = registry.validate(strict=True)

        after_stats = {
            report.expected_path: Path(report.expected_path).stat().st_mtime_ns
            for report in reports
            if Path(report.expected_path).exists()
        }
        self.assertEqual(before_stats, after_stats)
        self.assertTrue(all(report.status == "present" for report in reports))

    def test_project_report_contains_expected_related_region_codes(self) -> None:
        reports = {report.asset_id: report for report in AnnotatedScreenshotRegistry().validate(strict=True)}

        self.assertEqual(["R01", "R02", "R03", "R04", "R05"], reports["favorite_players_page_annotated"].to_dict()["related_region_codes"])
        self.assertEqual(["B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08"], reports["buy_player_window_annotated"].to_dict()["related_region_codes"])
        self.assertEqual(["S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08"], reports["sell_player_window_annotated"].to_dict()["related_region_codes"])

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = inspect.getsource(registry_module)
        forbidden_imports = [
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "cv2",
            "ActionExecutor",
            "template_matcher",
            "popup_detector",
            "subprocess",
            "socket",
            "ctypes",
        ]
        for forbidden in forbidden_imports:
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
