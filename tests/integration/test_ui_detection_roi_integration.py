from pathlib import Path
import importlib.util
import sys
import unittest

from fc_auto.vision.ui_detection_roi import (
    DIAGNOSTIC_ONLY_ROI,
    EXPANDED_ROI_READY,
    NEEDS_MANUAL_REVIEW,
    UiDetectionRoiChecker,
)


PROJECT_TEMPLATE_DIR = Path("assets/templates/fc_online")
PROJECT_REGION_CONFIG = Path("configs/regions/fc_online_regions.example.yaml")
SCRIPT_PATH = Path("scripts/check_ui_detection.py")


_SPEC = importlib.util.spec_from_file_location("check_ui_detection", SCRIPT_PATH)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError("Unable to load scripts/check_ui_detection.py")
check_ui_detection = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = check_ui_detection
_SPEC.loader.exec_module(check_ui_detection)


class UiDetectionRoiIntegrationTests(unittest.TestCase):
    def test_project_roi_report_reads_templates_and_regions_read_only(self) -> None:
        paths = tuple(PROJECT_TEMPLATE_DIR.glob("*.png")) + (PROJECT_REGION_CONFIG,)
        stats_before = {path: path.stat().st_mtime_ns for path in paths}

        report = UiDetectionRoiChecker(
            template_base_dir=PROJECT_TEMPLATE_DIR,
            budget_limit=50_000,
        ).check(PROJECT_REGION_CONFIG)

        stats_after = {path: path.stat().st_mtime_ns for path in paths}
        self.assertEqual(stats_before, stats_after)
        self.assertFalse(report.automation_ready)
        self.assertIn(DIAGNOSTIC_ONLY_ROI, report.status_counts())
        self.assertIn(EXPANDED_ROI_READY, report.status_counts())
        self.assertIn(NEEDS_MANUAL_REVIEW, report.status_counts())

    def test_project_roi_classifies_windows_and_fallback_buttons(self) -> None:
        report = UiDetectionRoiChecker(
            template_base_dir=PROJECT_TEMPLATE_DIR,
            budget_limit=50_000,
        ).check(PROJECT_REGION_CONFIG)
        by_target = {result.target_id: result for result in report.results}

        self.assertEqual(NEEDS_MANUAL_REVIEW, by_target["buy_window"].roi_status)
        self.assertEqual(NEEDS_MANUAL_REVIEW, by_target["sell_window"].roi_status)
        self.assertEqual(EXPANDED_ROI_READY, by_target["buy_cancel_button"].roi_status)
        self.assertEqual("B01", by_target["buy_cancel_button"].selected_region_id)
        self.assertIsNotNone(by_target["buy_cancel_button"].expanded_roi)
        self.assertTrue(by_target["buy_cancel_button"].expanded_roi.template_fits)
        self.assertEqual(DIAGNOSTIC_ONLY_ROI, by_target["buy_open_button"].roi_status)
        self.assertTrue(by_target["buy_open_button"].expanded_roi.fallback_parent_required)

    def test_diagnostic_script_output_includes_roi_strategy(self) -> None:
        lines, ready = check_ui_detection.run_diagnostics(
            template_dir=PROJECT_TEMPLATE_DIR,
            region_config=PROJECT_REGION_CONFIG,
            reference_dir=Path("assets/screenshots/reference"),
            annotated_dir=Path("assets/screenshots/annotated"),
            threshold=0.95,
            max_search_positions=50_000,
        )

        output = "\n".join(lines)
        self.assertTrue(ready)
        self.assertIn("ROI Strategy Review:", output)
        self.assertIn("automation ready: NO", output)
        self.assertIn("expanded_roi_ready", output)
        self.assertIn("diagnostic_only_roi", output)
        self.assertIn("needs_manual_review", output)
        self.assertIn("expanded=", output)


if __name__ == "__main__":
    unittest.main()
