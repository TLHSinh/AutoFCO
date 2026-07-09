from pathlib import Path
import importlib.util
import sys
import unittest

from fc_auto.vision.ui_detection_budget import UiDetectionBudgetChecker


PROJECT_TEMPLATE_DIR = Path("assets/templates/fc_online")
PROJECT_REGION_CONFIG = Path("configs/regions/fc_online_regions.example.yaml")
SCRIPT_PATH = Path("scripts/check_ui_detection.py")


_SPEC = importlib.util.spec_from_file_location("check_ui_detection", SCRIPT_PATH)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError("Unable to load scripts/check_ui_detection.py")
check_ui_detection = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = check_ui_detection
_SPEC.loader.exec_module(check_ui_detection)


class UiDetectionBudgetIntegrationTests(unittest.TestCase):
    def test_project_budget_report_reads_templates_and_regions_read_only(self) -> None:
        paths = tuple(PROJECT_TEMPLATE_DIR.glob("*.png")) + (PROJECT_REGION_CONFIG,)
        stats_before = {path: path.stat().st_mtime_ns for path in paths}

        report = UiDetectionBudgetChecker(
            template_base_dir=PROJECT_TEMPLATE_DIR,
            budget_limit=50_000,
        ).check(PROJECT_REGION_CONFIG)

        stats_after = {path: path.stat().st_mtime_ns for path in paths}
        self.assertEqual(stats_before, stats_after)
        self.assertIn("review_needed", report.status_counts())
        self.assertIn("over_budget", report.status_counts())
        self.assertTrue(all(result.selected_region_id for result in report.results))

    def test_project_budget_can_mark_large_diagnostics_as_skipped(self) -> None:
        report = UiDetectionBudgetChecker(
            template_base_dir=PROJECT_TEMPLATE_DIR,
            budget_limit=50_000,
            skip_over_budget=True,
        ).check(PROJECT_REGION_CONFIG)
        statuses = report.status_counts()

        self.assertIn("skipped_by_budget", statuses)
        self.assertIn("review_needed", statuses)
        self.assertTrue(any(result.should_skip for result in report.results))

    def test_diagnostic_script_output_includes_budget_status(self) -> None:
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
        self.assertIn("Search Budget Review:", output)
        self.assertIn("budget limit: 50000", output)
        self.assertIn("skipped_by_budget", output)
        self.assertIn("review_needed", output)


if __name__ == "__main__":
    unittest.main()
