from __future__ import annotations

import json
import os
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.domain.enums import ActionType, StopReason, WorkflowState
from fc_auto.ui import main_window as main_window_module
from fc_auto.workflow.workflow_engine import WorkflowEngineResult


PYSIDE_AVAILABLE = main_window_module.PYSIDE_AVAILABLE

if PYSIDE_AVAILABLE:
    from PySide6.QtWidgets import QApplication


class FakeWorkflowEngine:
    def run(self, context, *, price_source, submitter, metadata=None, **kwargs):
        return WorkflowEngineResult(
            action_type=context.action_type,
            status=WorkflowState.SUCCESS,
            reason=StopReason.BUY_SUCCESS if context.action_type == ActionType.BUY else StopReason.SELL_SUCCESS,
            attempts=1,
            target_price=150000,
            last_price=140000,
            current_price=150000,
            success=True,
            events=["EXPORT_INTEGRATION_SUCCEEDED"],
            state_history=[{"from_state": "IDLE", "to_state": "SUCCESS"}],
            metadata={"source": "log_export_integration"},
        )


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class LogExportIntegrationTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_main_window_mock_logs_can_be_exported_to_json(self) -> None:
        window = main_window_module.MainWindow(workflow_engine=FakeWorkflowEngine())
        window.workflow_type_combo.setCurrentText("BUY")

        window._on_start_mock()
        with TemporaryDirectory() as tmp:
            path = window.log_panel.export_logs_to(tmp, format="json")

            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["workflow_result"]["action_type"], "BUY")
            self.assertEqual(data["workflow_result"]["target_price"], 150000)
            self.assertIn("EXPORT_INTEGRATION_SUCCEEDED", data["logs"])
            self.assertEqual(data["metadata"]["source"], "log_panel")


if __name__ == "__main__":
    unittest.main()
