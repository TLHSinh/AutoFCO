from __future__ import annotations

import inspect
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.automation.safety_controller import SafetyState
from fc_auto.ui import control_panel as control_panel_module
from fc_auto.ui import main_window as main_window_module
from test_main_window import FakeWorkflowEngine, make_result


PYSIDE_AVAILABLE = control_panel_module.PYSIDE_AVAILABLE

if PYSIDE_AVAILABLE:
    from PySide6.QtWidgets import QApplication


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class ControlPanelTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def make_panel(self) -> control_panel_module.ControlPanel:
        return control_panel_module.ControlPanel()

    def test_control_panel_can_be_instantiated(self) -> None:
        panel = self.make_panel()

        self.assertEqual(panel.title(), "Mock Controls")

    def test_default_mock_dry_run_indicator(self) -> None:
        panel = self.make_panel()

        self.assertIn("MOCK", panel.mode_label.text())
        self.assertIn("DRY-RUN", panel.mode_label.text())

    def test_idle_button_state(self) -> None:
        panel = self.make_panel()

        self.assertTrue(panel.start_button.isEnabled())
        self.assertFalse(panel.pause_button.isEnabled())
        self.assertFalse(panel.resume_button.isEnabled())
        self.assertFalse(panel.stop_button.isEnabled())
        self.assertTrue(panel.emergency_stop_button.isEnabled())
        self.assertTrue(panel.reset_button.isEnabled())

    def test_running_button_state(self) -> None:
        panel = self.make_panel()

        panel.set_running()

        self.assertFalse(panel.start_button.isEnabled())
        self.assertTrue(panel.pause_button.isEnabled())
        self.assertFalse(panel.resume_button.isEnabled())
        self.assertTrue(panel.stop_button.isEnabled())
        self.assertTrue(panel.emergency_stop_button.isEnabled())
        self.assertFalse(panel.reset_button.isEnabled())

    def test_paused_button_state(self) -> None:
        panel = self.make_panel()

        panel.set_paused()

        self.assertFalse(panel.start_button.isEnabled())
        self.assertFalse(panel.pause_button.isEnabled())
        self.assertTrue(panel.resume_button.isEnabled())
        self.assertTrue(panel.stop_button.isEnabled())

    def test_stopped_button_state(self) -> None:
        panel = self.make_panel()

        panel.set_stopped()

        self.assertTrue(panel.start_button.isEnabled())
        self.assertFalse(panel.stop_button.isEnabled())
        self.assertTrue(panel.reset_button.isEnabled())

    def test_emergency_stopped_button_state(self) -> None:
        panel = self.make_panel()

        panel.set_emergency_stopped()

        self.assertFalse(panel.start_button.isEnabled())
        self.assertFalse(panel.emergency_stop_button.isEnabled())
        self.assertTrue(panel.reset_button.isEnabled())


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class MainWindowControlPanelTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def make_window(self) -> main_window_module.MainWindow:
        return main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_result(main_window_module.ActionType.BUY))
        )

    def test_start_mock_button_uses_injected_workflow_engine(self) -> None:
        fake_engine = FakeWorkflowEngine(make_result(main_window_module.ActionType.BUY))
        window = main_window_module.MainWindow(workflow_engine=fake_engine)

        window.start_button.click()

        self.assertEqual(len(fake_engine.calls), 1)
        self.assertIn("finished", window.status_label.text().lower())

    def test_pause_button_updates_status_and_safety_state(self) -> None:
        window = self.make_window()

        window._on_pause_mock()

        self.assertIn("paused", window.status_label.text().lower())
        self.assertEqual(window.safety_controller.state, SafetyState.PAUSED)
        self.assertTrue(window.resume_button.isEnabled())

    def test_resume_button_updates_status_and_safety_state(self) -> None:
        window = self.make_window()
        window._on_pause_mock()

        window._on_resume_mock()

        self.assertIn("resumed", window.status_label.text().lower())
        self.assertEqual(window.safety_controller.state, SafetyState.RUNNING)
        self.assertTrue(window.pause_button.isEnabled())

    def test_stop_button_updates_status_and_safety_state(self) -> None:
        window = self.make_window()
        window.control_panel.set_running()

        window.stop_button.click()

        self.assertIn("stopped", window.status_label.text().lower())
        self.assertEqual(window.safety_controller.state, SafetyState.STOPPED)
        self.assertFalse(window.stop_button.isEnabled())

    def test_emergency_stop_button_updates_status_and_safety_state(self) -> None:
        window = self.make_window()

        window.emergency_stop_button.click()

        self.assertIn("emergency stopped", window.status_label.text().lower())
        self.assertEqual(window.safety_controller.state, SafetyState.EMERGENCY_STOPPED)
        self.assertFalse(window.emergency_stop_button.isEnabled())

    def test_reset_button_clears_result_history_and_status(self) -> None:
        window = self.make_window()
        window.result_summary.setPlainText("previous result")
        window.history_list.addItem("IDLE -> SUCCESS")
        window.last_result = make_result(main_window_module.ActionType.BUY)

        window.reset_button.click()

        self.assertIsNone(window.last_result)
        self.assertIn("Ready", window.status_label.text())
        self.assertIn("No mock workflow", window.result_summary.toPlainText())
        self.assertEqual(window.history_list.count(), 0)
        self.assertEqual(window.safety_controller.state, SafetyState.READY)

    def test_main_window_exposes_control_panel(self) -> None:
        window = self.make_window()

        self.assertIs(window.start_button, window.control_panel.start_button)
        self.assertIs(window.stop_button, window.control_panel.stop_button)


class ControlPanelSourceTests(unittest.TestCase):
    def test_no_real_automation_or_capture_dependencies_are_used(self) -> None:
        source = inspect.getsource(control_panel_module)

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
