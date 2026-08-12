from __future__ import annotations

import inspect
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.domain.enums import ActionType, StopReason, WorkflowState
from fc_auto.ui import log_panel as log_panel_module
from fc_auto.ui import main_window as main_window_module
from fc_auto.ui.live_buy_event_parser import ParsedLiveBuyEvent
from fc_auto.ui.live_buy_models import UiRunPaths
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


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class LiveBuyLogPanelUxTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def make_panel(self) -> log_panel_module.LiveBuyLogPanel:
        return log_panel_module.LiveBuyLogPanel()

    def test_summary_events_files_raw_and_command_sections_exist(self) -> None:
        panel = self.make_panel()

        self.assertTrue(panel.summary_card.is_expanded)
        self.assertTrue(panel.events_card.is_expanded)
        self.assertFalse(panel.raw_card.is_expanded)
        self.assertFalse(panel.command_card.is_expanded)
        self.assertTrue(panel.files_card.is_expanded)

    def test_empty_running_success_and_error_states_are_textual(self) -> None:
        panel = self.make_panel()

        self.assertIn("EMPTY", panel.result_value.text())
        panel.set_running(True)
        self.assertIn("RUNNING", panel.result_value.text())
        panel.append_event(
            ParsedLiveBuyEvent("", "12:00:00", "SUCCESS", "completed")
        )
        self.assertIn("SUCCESS", panel.result_value.text())
        panel.clear_live_logs()
        panel.append_event(
            ParsedLiveBuyEvent("ERROR raw", "12:00:01", "ERROR", "friendly failure")
        )
        self.assertIn("friendly failure", panel.last_error_value.text())
        self.assertEqual(panel.last_error_value.toolTip(), "ERROR raw")

    def test_price_submit_and_stop_metadata_update_latest_summary(self) -> None:
        panel = self.make_panel()
        panel.append_event(
            ParsedLiveBuyEvent(
                "",
                "12:00:00",
                "SUBMITTED_NOT_VERIFIED",
                "",
                metadata={
                    "LastMaxPrice": "572,000B",
                    "CurrentMaxPrice": "629,000B",
                    "submission_attempted": True,
                    "stop_reason": "ORDER_ROW_UNREADABLE",
                    "elapsed_ms": 1250,
                },
            )
        )

        self.assertIn("572,000B", panel.prices_value.text())
        self.assertIn("629,000B", panel.prices_value.text())
        self.assertIn("Đã gửi", panel.submit_state_value.text())
        self.assertEqual(panel.stop_reason_value.text(), "ORDER_ROW_UNREADABLE")
        self.assertIn("SUBMITTED_NOT_VERIFIED", panel.result_value.text())

    def test_normal_stdout_is_not_classified_as_error(self) -> None:
        panel = self.make_panel()

        self.assertEqual(panel._stream_severity("ordinary output", "stdout"), "normal")
        self.assertEqual(panel._stream_severity("INFO started", "stdout"), "info")
        self.assertEqual(panel._stream_severity("SUCCESS", "stdout"), "success")
        self.assertEqual(panel._stream_severity("WARNING", "stdout"), "warning")
        self.assertEqual(panel._stream_severity("ERROR", "stderr"), "error")

    def test_file_labels_show_filename_and_retain_full_path(self) -> None:
        panel = self.make_panel()
        paths = UiRunPaths(
            event_log=Path("exports/logs/events.jsonl"),
            price_read_log=Path("exports/logs/prices.log"),
            output_json=Path("exports/diagnostics/result.json"),
        )

        panel.set_run_paths(paths)

        self.assertEqual(panel.event_log_path_value.text(), "events.jsonl")
        self.assertEqual(panel.event_log_path_value.property("fullPath"), str(paths.event_log))
        self.assertEqual(panel.event_log_path_value.toolTip(), str(paths.event_log))

    def test_vietnamese_filters_and_actions_are_complete(self) -> None:
        panel = self.make_panel()
        panel.retranslate_ui("vi")

        self.assertEqual(panel.filter_buttons["All"].text(), "Tất cả")
        self.assertEqual(panel.filter_buttons["Safety"].text(), "An toàn")
        self.assertEqual(panel.filter_buttons["Errors"].text(), "Lỗi")
        self.assertEqual(panel.open_latest_log_button.text(), "Mở log mới nhất")
        self.assertEqual(panel.copy_last_error_button.text(), "Sao chép lỗi gần nhất")

    def test_filters_are_exclusive_and_keyboard_accessible(self) -> None:
        panel = self.make_panel()
        panel.set_event_filter("OCR")

        self.assertTrue(panel.filter_buttons["OCR"].isChecked())
        self.assertFalse(panel.filter_buttons["All"].isChecked())
        self.assertTrue(panel.filter_buttons["OCR"].accessibleName())
        self.assertTrue(panel.parsed_events.accessibleDescription())

    def test_log_layout_reflows_at_all_supported_widths(self) -> None:
        panel = self.make_panel()
        for width in (300, 320, 360, 480, 620, 760, 1000):
            panel.reflow(width)
            self.assertLessEqual(panel.minimumWidth(), 0)
            self.assertEqual(panel.event_log_path_value.minimumWidth(), 0)

    def test_overflow_keeps_less_common_operations_accessible(self) -> None:
        panel = self.make_panel()
        action_text = {action.text() for action in panel.more_menu.actions()}

        self.assertIn("Copy Command", action_text)
        self.assertIn("Open Output JSON", action_text)
        self.assertIn("Save Visible Log", action_text)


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
