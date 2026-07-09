from __future__ import annotations

import inspect
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.domain.enums import ActionType, SpeedMode
from fc_auto.ui import config_panel as config_panel_module
from fc_auto.ui import main_window as main_window_module


PYSIDE_AVAILABLE = config_panel_module.PYSIDE_AVAILABLE

if PYSIDE_AVAILABLE:
    from PySide6.QtWidgets import QApplication


class ConfigPanelValueTests(unittest.TestCase):
    def test_config_values_serialize_to_dict(self) -> None:
        values = config_panel_module.ConfigPanelValues(
            action_type=ActionType.BUY,
            player_row=2,
            quantity=1,
            reset_start_expression="L-40",
            reset_end_expression="C-15",
            retry_interval_ms=100,
            max_retry=5,
            speed_mode=SpeedMode.NORMAL,
        )

        self.assertEqual(
            values.to_dict(),
            {
                "action_type": "BUY",
                "player_row": 2,
                "quantity": 1,
                "reset_start_expression": "L-40",
                "reset_end_expression": "C-15",
                "retry_interval_ms": 100,
                "max_retry": 5,
                "speed_mode": "NORMAL",
                "mock_mode": True,
            },
        )


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class ConfigPanelTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def make_panel(self) -> config_panel_module.ConfigPanel:
        return config_panel_module.ConfigPanel()

    def test_config_panel_can_be_instantiated(self) -> None:
        panel = self.make_panel()

        self.assertEqual(panel.title(), "Mock Workflow Configuration")

    def test_default_mock_dry_run_indicator(self) -> None:
        panel = self.make_panel()

        self.assertIn("MOCK", panel.mode_label.text())
        self.assertIn("DRY-RUN", panel.mode_label.text())

    def test_buy_sell_selection(self) -> None:
        panel = self.make_panel()

        panel.workflow_type_combo.setCurrentText("SELL")

        self.assertEqual(panel.selected_action_type(), ActionType.SELL)

    def test_row_position_input(self) -> None:
        panel = self.make_panel()

        panel.row_input.setText("4")

        self.assertEqual(panel.player_row(), 4)

    def test_reset_expression_input(self) -> None:
        panel = self.make_panel()

        panel.reset_start_input.setText("l-40")
        panel.reset_end_input.setText("c-15")

        self.assertEqual(panel.reset_start_expression(), "L-40")
        self.assertEqual(panel.reset_end_expression(), "C-15")

    def test_max_retry_input(self) -> None:
        panel = self.make_panel()

        panel.max_retry_input.setText("9")

        self.assertEqual(panel.max_retry(), 9)

    def test_config_collection_into_structured_object(self) -> None:
        panel = self.make_panel()
        panel.workflow_type_combo.setCurrentText("SELL")
        panel.row_input.setText("3")
        panel.quantity_input.setText("2")
        panel.reset_start_input.setText("L-55")
        panel.reset_end_input.setText("C-15")
        panel.retry_interval_input.setText("200")
        panel.max_retry_input.setText("8")
        panel.speed_mode_combo.setCurrentText("FAST")

        values = panel.collect_config()

        self.assertEqual(values.action_type, ActionType.SELL)
        self.assertEqual(values.player_row, 3)
        self.assertEqual(values.quantity, 2)
        self.assertEqual(values.reset_start_expression, "L-55")
        self.assertEqual(values.reset_end_expression, "C-15")
        self.assertEqual(values.retry_interval_ms, 200)
        self.assertEqual(values.max_retry, 8)
        self.assertEqual(values.speed_mode, SpeedMode.FAST)
        self.assertTrue(values.mock_mode)

    def test_invalid_row_validation(self) -> None:
        panel = self.make_panel()
        panel.row_input.setText("0")

        with self.assertRaisesRegex(ValueError, "Favorite-list row position"):
            panel.collect_config()

    def test_invalid_max_retry_validation(self) -> None:
        panel = self.make_panel()
        panel.max_retry_input.setText("0")

        with self.assertRaisesRegex(ValueError, "Max retry"):
            panel.collect_config()

    def test_invalid_reset_expression_validation(self) -> None:
        panel = self.make_panel()
        panel.reset_start_input.setText("bad")

        with self.assertRaisesRegex(ValueError, "Reset start"):
            panel.collect_config()

    def test_main_window_can_read_config_panel_values(self) -> None:
        window = main_window_module.MainWindow()
        window.workflow_type_combo.setCurrentText("SELL")
        window.row_input.setText("6")
        window.max_retry_input.setText("12")

        values = window.validate_inputs()

        self.assertEqual(values.action_type, ActionType.SELL)
        self.assertEqual(values.player_row, 6)
        self.assertEqual(values.max_retry, 12)


class ConfigPanelSourceTests(unittest.TestCase):
    def test_no_real_automation_or_capture_dependencies_are_used(self) -> None:
        source = inspect.getsource(config_panel_module)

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
        ]
        for term in forbidden_terms:
            self.assertNotIn(term, source)


if __name__ == "__main__":
    unittest.main()
