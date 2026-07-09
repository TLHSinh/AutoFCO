from __future__ import annotations

import inspect
import os
import unittest
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.safety.action_plan_builder import SemanticActionPlanBuilder
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.ui import plan_preview_panel as plan_preview_panel_module


PYSIDE_AVAILABLE = plan_preview_panel_module.PYSIDE_AVAILABLE

if PYSIDE_AVAILABLE:
    from PySide6.QtWidgets import QApplication


EXAMPLE_CONFIG = Path("configs/regions/fc_online_regions.example.yaml")


def build_plan(workflow_type: str = "BUY"):
    regions = RegionConfigLoader().load_from_path(EXAMPLE_CONFIG)
    builder = SemanticActionPlanBuilder(
        clock=lambda: datetime(2026, 7, 9, 9, 0, tzinfo=timezone.utc)
    )
    if workflow_type == "BUY":
        return builder.build_buy_plan(
            regions,
            favorite_row=1,
            reset_window_expression="L-40 -> C-15",
        )
    return builder.build_sell_plan(
        regions,
        favorite_row=2,
        reset_window_expression="L-40 -> C-15",
    )


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class PlanPreviewPanelTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def make_panel(self) -> plan_preview_panel_module.PlanPreviewPanel:
        return plan_preview_panel_module.PlanPreviewPanel()

    def test_plan_preview_panel_can_be_instantiated(self) -> None:
        panel = self.make_panel()

        self.assertEqual(panel.title(), "Dry-Run Plan Preview")

    def test_default_mock_dry_run_indicator(self) -> None:
        panel = self.make_panel()

        self.assertIn("MOCK", panel.mode_label.text())
        self.assertIn("DRY-RUN", panel.mode_label.text())

    def test_display_buy_plan(self) -> None:
        panel = self.make_panel()

        panel.display_plan(build_plan("BUY"))

        self.assertIn("Workflow: BUY", panel.summary_label.text())
        self.assertEqual(panel.step_table.rowCount(), 10)

    def test_display_sell_plan(self) -> None:
        panel = self.make_panel()

        panel.display_plan(build_plan("SELL"))

        self.assertIn("Workflow: SELL", panel.summary_label.text())
        self.assertEqual(panel.step_table.item(0, 1).text(), "favorite.select_row_2")

    def test_step_order_display(self) -> None:
        panel = self.make_panel()

        panel.display_plan(build_plan("BUY"))

        self.assertEqual(panel.step_table.item(0, 1).text(), "favorite.select_row_1")
        self.assertEqual(panel.step_table.item(9, 1).text(), "buy.verify_order_table_last_row")

    def test_click_point_display_for_click_steps(self) -> None:
        panel = self.make_panel()

        panel.display_plan(build_plan("BUY"))

        self.assertEqual(panel.step_table.item(0, 4).text(), "539, 304")
        self.assertEqual(panel.step_table.item(8, 4).text(), "1235, 876")

    def test_non_click_read_step_displays_no_click_point(self) -> None:
        panel = self.make_panel()

        panel.display_plan(build_plan("BUY"))

        self.assertEqual(panel.step_table.item(2, 1).text(), "buy.read_max_price")
        self.assertEqual(panel.step_table.item(2, 4).text(), "-")

    def test_error_display_for_plan_failure(self) -> None:
        panel = self.make_panel()

        panel.display_error("favorite.select_row_3 is not mapped")

        self.assertIn("failed", panel.summary_label.text().lower())
        self.assertIn("favorite.select_row_3", panel.error_label.text())
        self.assertEqual(panel.step_table.rowCount(), 0)

    def test_clear_reset_behavior(self) -> None:
        panel = self.make_panel()
        panel.display_plan(build_plan("BUY"))

        panel.clear_preview()

        self.assertIsNone(panel.latest_plan)
        self.assertEqual(panel.step_table.rowCount(), 0)
        self.assertIn("No dry-run plan", panel.summary_label.text())


class PlanPreviewPanelSourceTests(unittest.TestCase):
    def test_no_real_automation_or_capture_dependencies_are_used(self) -> None:
        source = inspect.getsource(plan_preview_panel_module)

        forbidden_terms = [
            "pyautogui",
            "pynput",
            "mouse_controller",
            "keyboard_controller",
            "ocr_service",
            "paddle",
            "tesseract",
            "screen_capture",
            "action_executor",
            "template_matcher",
            "popup_detector",
            "anti_cheat",
        ]
        for term in forbidden_terms:
            self.assertNotIn(term, source)


if __name__ == "__main__":
    unittest.main()
