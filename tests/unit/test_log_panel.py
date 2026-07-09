from __future__ import annotations

import inspect
import json
import os
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.domain.enums import ActionType, StopReason, WorkflowState
from fc_auto.ui import log_panel as log_panel_module
from fc_auto.ui import main_window as main_window_module
from fc_auto.workflow.workflow_engine import WorkflowEngineResult
from test_main_window import FakeWorkflowEngine, make_result


PYSIDE_AVAILABLE = log_panel_module.PYSIDE_AVAILABLE

if PYSIDE_AVAILABLE:
    from PySide6.QtWidgets import QApplication


def make_failure_result(action_type: ActionType = ActionType.BUY) -> WorkflowEngineResult:
    return WorkflowEngineResult(
        action_type=action_type,
        status=WorkflowState.FAILED,
        reason=StopReason.CRITICAL_ERROR,
        attempts=2,
        target_price=None,
        last_price=140000,
        current_price=140000,
        success=False,
        events=["WORKFLOW_FAILED", "Critical mock failure"],
        state_history=[
            {"from_state": "IDLE", "to_state": "READ_BASE_PRICE"},
            {"from_state": "READ_BASE_PRICE", "to_state": "FAILED"},
        ],
        metadata={"source": "unit"},
    )


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class LogPanelTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def make_panel(self) -> log_panel_module.LogPanel:
        return log_panel_module.LogPanel()

    def test_log_panel_can_be_instantiated(self) -> None:
        panel = self.make_panel()

        self.assertEqual(panel.title(), "Mock Logs")

    def test_default_mock_dry_run_indicator(self) -> None:
        panel = self.make_panel()

        self.assertIn("MOCK", panel.mode_label.text())
        self.assertIn("DRY-RUN", panel.mode_label.text())

    def test_append_log_message(self) -> None:
        panel = self.make_panel()

        panel.append_event("Mock event")

        self.assertIn("Mock event", panel.event_log.toPlainText())

    def test_clear_log_messages(self) -> None:
        panel = self.make_panel()
        panel.append_event("Mock event")
        panel.history_list.addItem("IDLE -> SUCCESS")
        panel.result_summary.setPlainText("result")

        panel.clear_logs()

        self.assertEqual(panel.event_log.toPlainText(), "")
        self.assertEqual(panel.history_list.count(), 0)
        self.assertEqual(panel.result_summary.toPlainText(), "")

    def test_display_buy_result_summary(self) -> None:
        panel = self.make_panel()

        panel.display_result(make_result(ActionType.BUY))

        self.assertIn("Action: BUY", panel.result_summary.toPlainText())
        self.assertIn("Target price: 150000", panel.result_summary.toPlainText())

    def test_display_sell_result_summary(self) -> None:
        panel = self.make_panel()

        panel.display_result(make_result(ActionType.SELL))

        self.assertIn("Action: SELL", panel.result_summary.toPlainText())
        self.assertIn("Target price: 110000", panel.result_summary.toPlainText())

    def test_display_state_history(self) -> None:
        panel = self.make_panel()

        panel.display_result(make_failure_result())

        self.assertEqual(panel.history_list.count(), 2)
        self.assertEqual(panel.history_list.item(1).text(), "READ_BASE_PRICE -> FAILED")

    def test_display_failure_error_summary(self) -> None:
        panel = self.make_panel()

        panel.display_result(make_failure_result())

        self.assertIn("FAILED", panel.result_summary.toPlainText())
        self.assertIn("CRITICAL_ERROR", panel.result_summary.toPlainText())
        self.assertIn("did not succeed", panel.event_log.toPlainText())

    def test_set_idle_shows_default_summary(self) -> None:
        panel = self.make_panel()

        panel.set_idle()

        self.assertIn("No mock workflow", panel.result_summary.toPlainText())

    def test_export_logs_button_is_available(self) -> None:
        panel = self.make_panel()

        self.assertEqual(panel.export_button.text(), "Export Logs")

    def test_export_logs_to_temporary_directory(self) -> None:
        panel = self.make_panel()
        panel.append_event("Mock event")
        panel.display_result(make_result(ActionType.BUY))

        with TemporaryDirectory() as tmp:
            path = panel.export_logs_to(tmp, format="json")

            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(path.exists())
            self.assertEqual(data["workflow_result"]["action_type"], "BUY")
            self.assertIn("Mock event", data["logs"])
            self.assertIn("source", data["metadata"])
            self.assertEqual(panel.latest_export_path, path)
            self.assertIn(str(path), panel.export_status_label.text())

    def test_export_logs_to_text_format(self) -> None:
        panel = self.make_panel()
        panel.append_event("Mock event")

        with TemporaryDirectory() as tmp:
            path = panel.export_logs_to(tmp, format="text")

            self.assertEqual(path.suffix, ".txt")
            self.assertIn("Mock event", path.read_text(encoding="utf-8"))


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class MainWindowLogPanelTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_main_window_integrates_log_panel(self) -> None:
        window = main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_result(ActionType.BUY))
        )

        self.assertIs(window.result_summary, window.log_panel.result_summary)
        self.assertIs(window.history_list, window.log_panel.history_list)

    def test_start_mock_appends_events_and_result(self) -> None:
        window = main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_result(ActionType.BUY))
        )

        window._on_start_mock()

        self.assertIn("workflow started", window.event_log.toPlainText().lower())
        self.assertIn("WORKFLOW_SUCCEEDED", window.event_log.toPlainText())
        self.assertIn("Action: BUY", window.result_summary.toPlainText())

    def test_reset_clears_log_panel(self) -> None:
        window = main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_result(ActionType.BUY))
        )
        window.log_panel.append_event("old event")
        window.history_list.addItem("old transition")

        window._on_reset_mock()

        self.assertEqual(window.event_log.toPlainText(), "")
        self.assertEqual(window.history_list.count(), 0)
        self.assertIn("No mock workflow", window.result_summary.toPlainText())

    def test_stop_pause_resume_and_emergency_append_log_messages(self) -> None:
        window = main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_result(ActionType.BUY))
        )

        window._on_pause_mock()
        window._on_resume_mock()
        window._on_stop_mock()
        window._on_emergency_stop_mock()

        log_text = window.event_log.toPlainText().lower()
        self.assertIn("paused", log_text)
        self.assertIn("resumed", log_text)
        self.assertIn("stopped", log_text)
        self.assertIn("emergency", log_text)

    def test_failure_result_displays_error_summary(self) -> None:
        window = main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_failure_result())
        )

        window._on_start_mock()

        self.assertIn("FAILED", window.result_summary.toPlainText())
        self.assertIn("did not succeed", window.event_log.toPlainText())


class LogPanelSourceTests(unittest.TestCase):
    def test_no_real_automation_or_capture_dependencies_are_used(self) -> None:
        source = inspect.getsource(log_panel_module)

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
