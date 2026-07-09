from __future__ import annotations

import inspect
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.domain.enums import ActionType
from fc_auto.ui import main_window as main_window_module
from test_main_window import FakeWorkflowEngine, make_result


PYSIDE_AVAILABLE = main_window_module.PYSIDE_AVAILABLE

if PYSIDE_AVAILABLE:
    from PySide6.QtWidgets import QApplication


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class PlanPreviewUiIntegrationTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_main_window_plan_preview_uses_config_and_loaded_regions(self) -> None:
        window = main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_result(ActionType.BUY))
        )
        window.workflow_type_combo.setCurrentText("BUY")
        window.row_input.setText("1")
        window.reset_start_input.setText("L-40")
        window.reset_end_input.setText("C-15")

        window._on_preview_plan()

        self.assertEqual(window.plan_preview_panel.step_table.rowCount(), 10)
        self.assertIn("Workflow: BUY", window.plan_preview_panel.summary_label.text())
        self.assertIn("Favorite row: 1", window.plan_preview_panel.summary_label.text())
        self.assertIn("L-40 -> C-15", window.plan_preview_panel.summary_label.text())
        self.assertEqual(window.plan_preview_panel.step_table.item(8, 1).text(), "buy.confirm_order")
        self.assertEqual(window.plan_preview_panel.step_table.item(8, 2).text(), "B05")
        self.assertEqual(window.plan_preview_panel.step_table.item(8, 4).text(), "1235, 876")

    def test_preview_plan_does_not_call_workflow_engine_or_execute_actions(self) -> None:
        fake_engine = FakeWorkflowEngine(make_result(ActionType.SELL))
        window = main_window_module.MainWindow(workflow_engine=fake_engine)
        window.workflow_type_combo.setCurrentText("SELL")
        window.row_input.setText("2")

        window._on_preview_plan()

        self.assertEqual(fake_engine.calls, [])
        self.assertEqual(window.plan_preview_panel.step_table.item(8, 1).text(), "sell.confirm_order")


class PlanPreviewUiSourceTests(unittest.TestCase):
    def test_source_safety_has_no_real_execution_or_capture_dependencies(self) -> None:
        source = inspect.getsource(main_window_module)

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
