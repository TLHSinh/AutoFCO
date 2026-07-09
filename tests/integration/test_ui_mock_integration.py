from __future__ import annotations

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
    def __init__(self) -> None:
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
        action_type = context.action_type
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
            events=["INTEGRATION_WORKFLOW_SUCCEEDED"],
            state_history=[{"from_state": "IDLE", "to_state": "SUCCESS"}],
            metadata={"source": "ui_integration"},
        )


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class UiMockIntegrationTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_main_window_start_mock_reads_config_and_updates_status_and_logs(self) -> None:
        fake_engine = FakeWorkflowEngine()
        window = main_window_module.MainWindow(workflow_engine=fake_engine)
        window.workflow_type_combo.setCurrentText("SELL")
        window.row_input.setText("3")
        window.reset_start_input.setText("L-40")
        window.reset_end_input.setText("C-15")
        window.max_retry_input.setText("4")

        window._on_start_mock()

        self.assertEqual(len(fake_engine.calls), 1)
        context = fake_engine.calls[0]["context"]
        self.assertEqual(context.action_type, ActionType.SELL)
        self.assertEqual(context.player_row, 3)
        self.assertEqual(context.max_retry, 4)
        self.assertIn("Action: SELL", window.result_summary.toPlainText())
        self.assertIn("Target price: 110000", window.result_summary.toPlainText())
        self.assertIn("INTEGRATION_WORKFLOW_SUCCEEDED", window.event_log.toPlainText())
        self.assertIn("SUCCESS", window.status_panel.workflow_state_value.text())

    def test_reset_clears_mock_ui_after_injected_workflow_run(self) -> None:
        window = main_window_module.MainWindow(workflow_engine=FakeWorkflowEngine())

        window._on_start_mock()
        window._on_reset_mock()

        self.assertIn("Ready", window.status_label.text())
        self.assertIn("No mock workflow", window.result_summary.toPlainText())
        self.assertEqual(window.event_log.toPlainText(), "")
        self.assertEqual(window.history_list.count(), 0)


if __name__ == "__main__":
    unittest.main()
