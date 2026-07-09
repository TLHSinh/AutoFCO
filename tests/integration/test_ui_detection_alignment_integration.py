from pathlib import Path
import unittest

from fc_auto.vision.ui_detection_alignment import UiDetectionAlignmentChecker


PROJECT_TEMPLATE_DIR = Path("assets/templates/fc_online")
PROJECT_REGION_CONFIG = Path("configs/regions/fc_online_regions.example.yaml")


class UiDetectionAlignmentIntegrationTests(unittest.TestCase):
    def test_project_templates_and_regions_align_without_modifying_files(self) -> None:
        paths = tuple(PROJECT_TEMPLATE_DIR.glob("*.png")) + (PROJECT_REGION_CONFIG,)
        stats_before = {path: path.stat().st_mtime_ns for path in paths}

        report = UiDetectionAlignmentChecker(
            template_base_dir=PROJECT_TEMPLATE_DIR,
        ).check(PROJECT_REGION_CONFIG)

        stats_after = {path: path.stat().st_mtime_ns for path in paths}
        self.assertEqual(stats_before, stats_after)
        self.assertTrue(report.ready_for_diagnostics)
        self.assertFalse(any(result.status == "blocked" for result in report.results))

    def test_project_alignment_recommends_fallback_for_large_open_button_templates(self) -> None:
        report = UiDetectionAlignmentChecker(
            template_base_dir=PROJECT_TEMPLATE_DIR,
        ).check(PROJECT_REGION_CONFIG)
        by_target_and_template = {
            (result.target_id, result.template_filename): result
            for result in report.results
        }

        buy_open = by_target_and_template[("buy_open_button", "buy_button.png")]
        sell_open = by_target_and_template[("sell_open_button", "sell_button.png")]
        self.assertEqual("fallback_recommended", buy_open.status)
        self.assertEqual("R01", buy_open.recommended_region_id)
        self.assertEqual("fallback_recommended", sell_open.status)
        self.assertEqual("R01", sell_open.recommended_region_id)

    def test_project_alignment_keeps_window_templates_on_window_regions(self) -> None:
        report = UiDetectionAlignmentChecker(
            template_base_dir=PROJECT_TEMPLATE_DIR,
        ).check(PROJECT_REGION_CONFIG)
        by_target = {result.target_id: result for result in report.results}

        self.assertEqual("B01", by_target["buy_window"].recommended_region_id)
        self.assertEqual("S01", by_target["sell_window"].recommended_region_id)
        self.assertIn(by_target["buy_window"].status, {"ok", "review_needed"})
        self.assertIn(by_target["sell_window"].status, {"ok", "review_needed"})


if __name__ == "__main__":
    unittest.main()
