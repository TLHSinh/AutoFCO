from __future__ import annotations

import inspect
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.automation.safety_controller import SafetyState
from fc_auto.domain.enums import ActionType, StopReason, WorkflowState
from fc_auto.ui import main_window as main_window_module
from fc_auto.ui import status_panel as status_panel_module
from fc_auto.workflow.workflow_engine import WorkflowEngineResult
from test_main_window import FakeWorkflowEngine, make_result


PYSIDE_AVAILABLE = status_panel_module.PYSIDE_AVAILABLE and main_window_module.PYSIDE_AVAILABLE

if PYSIDE_AVAILABLE:
    from PySide6.QtWidgets import QApplication


def make_failure_result() -> WorkflowEngineResult:
    return WorkflowEngineResult(
        action_type=ActionType.BUY,
        status=WorkflowState.FAILED,
        reason=StopReason.CRITICAL_ERROR,
        attempts=3,
        target_price=None,
        last_price=140000,
        current_price=140000,
        success=False,
        events=["WORKFLOW_FAILED"],
        state_history=[{"from_state": "MONITOR_PRICE", "to_state": "FAILED"}],
        metadata={"last_error": "Mock submit failed"},
    )


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class StatusPanelTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def make_panel(self) -> status_panel_module.StatusPanel:
        return status_panel_module.StatusPanel()

    def test_status_panel_can_be_instantiated(self) -> None:
        panel = self.make_panel()

        self.assertEqual(panel.title(), "Mock Status")

    def test_default_mock_dry_run_indicator(self) -> None:
        panel = self.make_panel()

        self.assertIn("MOCK", panel.mode_label.text())
        self.assertIn("DRY-RUN", panel.mode_label.text())

    def test_default_idle_ready_status(self) -> None:
        panel = self.make_panel()

        self.assertIn("Ready", panel.summary_value.text())
        self.assertEqual(panel.workflow_state_value.text(), "IDLE")
        self.assertEqual(panel.safety_state_value.text(), "READY")

    def test_display_buy_result_summary(self) -> None:
        panel = self.make_panel()

        panel.display_result(make_result(ActionType.BUY), max_retry=5)

        self.assertEqual(panel.workflow_type_value.text(), "BUY")
        self.assertEqual(panel.workflow_state_value.text(), "SUCCESS")
        self.assertEqual(panel.target_price_value.text(), "150000")

    def test_display_sell_result_summary(self) -> None:
        panel = self.make_panel()

        panel.display_result(make_result(ActionType.SELL), max_retry=5)

        self.assertEqual(panel.workflow_type_value.text(), "SELL")
        self.assertEqual(panel.workflow_state_value.text(), "SUCCESS")
        self.assertEqual(panel.target_price_value.text(), "110000")

    def test_display_attempts_and_max_retry(self) -> None:
        panel = self.make_panel()

        panel.display_result(make_result(ActionType.BUY), max_retry=8)

        self.assertEqual(panel.attempts_value.text(), "1 / 8")

    def test_display_price_fields(self) -> None:
        panel = self.make_panel()

        panel.display_result(make_result(ActionType.BUY))

        self.assertEqual(panel.last_price_value.text(), "140000")
        self.assertEqual(panel.current_price_value.text(), "150000")
        self.assertEqual(panel.target_price_value.text(), "150000")

    def test_display_stop_reason(self) -> None:
        panel = self.make_panel()

        panel.display_result(make_result(ActionType.SELL))

        self.assertEqual(panel.stop_reason_value.text(), "SELL_SUCCESS")

    def test_display_error_failure_summary(self) -> None:
        panel = self.make_panel()

        panel.display_result(make_failure_result())

        self.assertEqual(panel.workflow_state_value.text(), "FAILED")
        self.assertEqual(panel.stop_reason_value.text(), "CRITICAL_ERROR")
        self.assertEqual(panel.last_error_value.text(), "Mock submit failed")

    def test_reset_clears_or_resets_status_panel(self) -> None:
        panel = self.make_panel()
        panel.display_result(make_failure_result())

        panel.set_idle()

        self.assertIn("Ready", panel.summary_value.text())
        self.assertEqual(panel.workflow_type_value.text(), "none")
        self.assertEqual(panel.last_error_value.text(), "-")


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class MainWindowStatusPanelTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_main_window_integrates_status_panel(self) -> None:
        window = main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_result(ActionType.BUY))
        )

        self.assertIs(window.status_label, window.status_panel.summary_value)
        self.assertIn("Ready", window.status_label.text())

    def test_start_mock_updates_status_panel(self) -> None:
        window = main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_result(ActionType.BUY))
        )

        window._on_start_mock()

        self.assertEqual(window.status_panel.workflow_type_value.text(), "BUY")
        self.assertEqual(window.status_panel.workflow_state_value.text(), "SUCCESS")
        self.assertEqual(window.status_panel.safety_state_value.text(), "READY")

    def test_pause_resume_stop_and_emergency_update_status_panel(self) -> None:
        window = main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_result(ActionType.BUY))
        )

        window._on_pause_mock()
        self.assertEqual(window.status_panel.workflow_state_value.text(), "PAUSED")
        self.assertEqual(window.status_panel.safety_state_value.text(), SafetyState.PAUSED.value)

        window._on_resume_mock()
        self.assertEqual(window.status_panel.workflow_state_value.text(), "RUNNING")
        self.assertEqual(window.status_panel.safety_state_value.text(), SafetyState.RUNNING.value)

        window._on_stop_mock()
        self.assertEqual(window.status_panel.workflow_state_value.text(), "STOPPED")
        self.assertEqual(window.status_panel.stop_reason_value.text(), "USER_STOP")

        window._on_emergency_stop_mock()
        self.assertEqual(window.status_panel.workflow_state_value.text(), "EMERGENCY_STOPPED")
        self.assertEqual(window.status_panel.stop_reason_value.text(), "EMERGENCY_STOP")

    def test_reset_resets_status_panel(self) -> None:
        window = main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_failure_result())
        )
        window._on_start_mock()

        window._on_reset_mock()

        self.assertIn("Ready", window.status_panel.summary_value.text())
        self.assertEqual(window.status_panel.workflow_state_value.text(), "IDLE")
        self.assertEqual(window.status_panel.last_error_value.text(), "-")


class StatusPanelSourceTests(unittest.TestCase):
    def test_no_real_automation_or_capture_dependencies_are_used(self) -> None:
        source = inspect.getsource(status_panel_module)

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
