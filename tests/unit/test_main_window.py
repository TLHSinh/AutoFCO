from __future__ import annotations

import inspect
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.domain.enums import ActionType, StopReason, WorkflowState
from fc_auto.ui import main_window as main_window_module
from fc_auto.workflow.workflow_engine import WorkflowEngineResult


PYSIDE_AVAILABLE = main_window_module.PYSIDE_AVAILABLE

if PYSIDE_AVAILABLE:
    from PySide6.QtWidgets import QApplication


class FakeWorkflowEngine:
    def __init__(self, result: WorkflowEngineResult) -> None:
        self.result = result
        self.calls: list[dict[str, object]] = []

    def run(self, context, *, price_source, submitter, metadata=None, **kwargs):
        self.calls.append(
            {
                "context": context,
                "price_source": price_source,
                "submitter": submitter,
                "metadata": metadata,
            }
        )
        return self.result


def make_result(action_type: ActionType) -> WorkflowEngineResult:
    reason = StopReason.BUY_SUCCESS if action_type == ActionType.BUY else StopReason.SELL_SUCCESS
    target_price = 150000 if action_type == ActionType.BUY else 110000
    return WorkflowEngineResult(
        action_type=action_type,
        status=WorkflowState.SUCCESS,
        reason=reason,
        attempts=1,
        target_price=target_price,
        last_price=140000,
        current_price=target_price,
        success=True,
        events=["WORKFLOW_SUCCEEDED"],
        state_history=[{"from_state": "IDLE", "to_state": "SUCCESS"}],
        metadata={"source": "unit"},
    )


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class MainWindowTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def make_window(self, action_type: ActionType = ActionType.BUY) -> main_window_module.MainWindow:
        return main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_result(action_type)),
            admin_checker=lambda: True,
        )

    def test_main_window_can_be_instantiated(self) -> None:
        window = self.make_window()

        self.assertEqual(window.windowTitle(), "FC Auto Desktop Automation")

    def test_main_window_uses_live_buy_dashboard_tabs(self) -> None:
        window = self.make_window()
        window.apply_language("vi")
        window.resize(700, 700)
        self._app.processEvents()

        tab_names = [window.tabs.tabText(index) for index in range(window.tabs.count())]

        self.assertEqual(tab_names, ["Chạy", "Chẩn đoán", "Hiệu chỉnh", "Nhật ký", "Cài đặt"])
        self.assertLessEqual(window.minimumWidth(), 520)
        self.assertLessEqual(window.minimumHeight(), 720)

    def test_execute_button_stays_clickable_so_preflight_can_explain_blocks(self) -> None:
        window = self.make_window()
        self.assertTrue(window.live_control_panel.execute_button.isEnabled())

    def test_static_submit_token_status_replaces_editable_token_inputs(self) -> None:
        window = self.make_window()
        window.apply_language("vi")
        self.assertFalse(hasattr(window.live_control_panel, "confirm_token_input"))
        self.assertFalse(hasattr(window.live_control_panel, "trusted_click_token_input"))
        self.assertIn("Token submit", window.live_control_panel.submit_token_status_label.text())

    def test_run_tab_retires_legacy_mock_panels_from_visible_composition(self) -> None:
        window = self.make_window()

        self.assertIsNone(window.config_panel.parent())
        self.assertIsNone(window.control_panel.parent())
        self.assertIsNone(window.status_panel.parent())
        self.assertEqual(len(window.run_sections), 13)

    def test_calibration_tab_contains_calibration_panel(self) -> None:
        window = self.make_window()

        self.assertIs(window.calibration_panel.parent(), window.calibration_section)
        self.assertGreaterEqual(window.calibration_panel.region_table.minimumHeight(), 240)

    def test_plan_preview_tab_contains_plan_preview_panel(self) -> None:
        window = self.make_window()

        self.assertIs(window.plan_preview_panel.parent(), window.plan_preview_section)

    def test_logs_tab_contains_log_panel(self) -> None:
        window = self.make_window()

        self.assertIs(window.log_panel.parent(), window.logs_section)

    def test_default_mode_clearly_indicates_mock_dry_run(self) -> None:
        window = self.make_window()

        self.assertIn("MOCK", window.mode_label.text())
        self.assertIn("DRY-RUN", window.mode_label.text())

    def test_workflow_type_can_be_selected(self) -> None:
        window = self.make_window()

        window.workflow_type_combo.setCurrentText("SELL")

        self.assertEqual(window.selected_action_type(), ActionType.SELL)

    def test_row_position_input_can_be_read_and_validated(self) -> None:
        window = self.make_window()
        window.row_input.setText("4")

        self.assertEqual(window.player_row(), 4)

    def test_max_retry_input_can_be_read_and_validated(self) -> None:
        window = self.make_window()
        window.max_retry_input.setText("7")

        self.assertEqual(window.max_retry(), 7)

    def test_start_mock_triggers_fake_workflow_engine(self) -> None:
        fake_engine = FakeWorkflowEngine(make_result(ActionType.BUY))
        window = main_window_module.MainWindow(workflow_engine=fake_engine, admin_checker=lambda: True)

        window._on_start_mock()

        self.assertEqual(len(fake_engine.calls), 1)
        self.assertEqual(fake_engine.calls[0]["context"].action_type, ActionType.BUY)

    def test_preview_plan_button_generates_buy_plan_from_config_values(self) -> None:
        window = self.make_window(ActionType.BUY)
        window.workflow_type_combo.setCurrentText("BUY")
        window.row_input.setText("1")

        window._on_preview_plan()

        self.assertIn("Workflow: BUY", window.plan_preview_panel.summary_label.text())
        self.assertEqual(window.plan_preview_panel.step_table.item(0, 1).text(), "favorite.select_row_1")
        self.assertEqual(window.plan_preview_panel.step_table.item(2, 1).text(), "buy.read_max_price")
        self.assertIn("plan preview generated", window.event_log.toPlainText().lower())

    def test_preview_plan_button_generates_sell_plan_from_config_values(self) -> None:
        window = self.make_window(ActionType.SELL)
        window.workflow_type_combo.setCurrentText("SELL")
        window.row_input.setText("2")

        window._on_preview_plan()

        self.assertIn("Workflow: SELL", window.plan_preview_panel.summary_label.text())
        self.assertEqual(window.plan_preview_panel.step_table.item(0, 1).text(), "favorite.select_row_2")
        self.assertEqual(window.plan_preview_panel.step_table.item(2, 1).text(), "sell.read_min_price")

    def test_preview_plan_unsupported_row_displays_error(self) -> None:
        window = self.make_window(ActionType.BUY)
        window.row_input.setText("3")

        window._on_preview_plan()

        self.assertIn("failed", window.plan_preview_panel.summary_label.text().lower())
        self.assertIn("favorite.select_row_3", window.plan_preview_panel.error_label.text())
        self.assertIn("Plan preview error", window.event_log.toPlainText())

    def test_buy_mock_result_is_displayed(self) -> None:
        window = self.make_window(ActionType.BUY)

        window._on_start_mock()

        self.assertIn("Action: BUY", window.result_summary.toPlainText())
        self.assertIn("Target price: 150000", window.result_summary.toPlainText())

    def test_sell_mock_result_is_displayed(self) -> None:
        fake_engine = FakeWorkflowEngine(make_result(ActionType.SELL))
        window = main_window_module.MainWindow(workflow_engine=fake_engine, admin_checker=lambda: True)
        window.workflow_type_combo.setCurrentText("SELL")

        window._on_start_mock()

        self.assertIn("Action: SELL", window.result_summary.toPlainText())
        self.assertIn("Target price: 110000", window.result_summary.toPlainText())

    def test_stop_button_updates_status_safely(self) -> None:
        window = self.make_window()

        window._on_stop_mock()

        self.assertIn("stopped", window.status_label.text().lower())
        self.assertFalse(window.stop_button.isEnabled())

    def test_reset_button_clears_status_safely(self) -> None:
        window = self.make_window()
        window.result_summary.setPlainText("old result")
        window.history_list.addItem("old transition")
        window.log_panel.append_event("old event")

        window._on_reset_mock()

        self.assertIn("Ready", window.status_label.text())
        self.assertIn("No mock workflow", window.result_summary.toPlainText())
        self.assertEqual(window.history_list.count(), 0)
        self.assertEqual(window.event_log.toPlainText(), "")
        self.assertIn("No dry-run plan", window.plan_preview_panel.summary_label.text())

    def test_invalid_row_position_is_rejected(self) -> None:
        fake_engine = FakeWorkflowEngine(make_result(ActionType.BUY))
        window = main_window_module.MainWindow(workflow_engine=fake_engine, admin_checker=lambda: True)
        window.row_input.setText("0")

        window._on_start_mock()

        self.assertEqual(fake_engine.calls, [])
        self.assertIn("Favorite-list row position", window.status_label.text())

    def test_invalid_max_retry_is_rejected(self) -> None:
        fake_engine = FakeWorkflowEngine(make_result(ActionType.BUY))
        window = main_window_module.MainWindow(workflow_engine=fake_engine, admin_checker=lambda: True)
        window.max_retry_input.setText("abc")

        window._on_start_mock()

        self.assertEqual(fake_engine.calls, [])
        self.assertIn("Max retry", window.status_label.text())


class MainWindowSourceTests(unittest.TestCase):
    def test_no_real_automation_or_capture_dependencies_are_used(self) -> None:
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
        ]
        for term in forbidden_terms:
            self.assertNotIn(term, source)


if __name__ == "__main__":
    unittest.main()
