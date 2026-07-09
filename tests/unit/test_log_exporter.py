from __future__ import annotations

from datetime import datetime, timezone
import inspect
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fc_auto.domain.enums import ActionType, StopReason, WorkflowState
from fc_auto.domain.errors import LogExportError
from fc_auto.logging_system.error_reporter import ErrorReport
from fc_auto.logging_system.log_exporter import LogExporter
from fc_auto.workflow.workflow_engine import WorkflowEngineResult


def fixed_now() -> datetime:
    return datetime(2026, 7, 9, 10, 15, 30, 123456, tzinfo=timezone.utc)


def make_result() -> WorkflowEngineResult:
    return WorkflowEngineResult(
        action_type=ActionType.BUY,
        status=WorkflowState.SUCCESS,
        reason=StopReason.BUY_SUCCESS,
        attempts=2,
        target_price=150000,
        last_price=140000,
        current_price=150000,
        success=True,
        events=["WORKFLOW_SUCCEEDED"],
        state_history=[{"from_state": "IDLE", "to_state": "SUCCESS"}],
        metadata={"source": "unit"},
    )


def make_error_report(metadata: dict[str, object] | None = None) -> ErrorReport:
    return ErrorReport(
        error_type="ValueError",
        message="boom",
        stack_trace="ValueError: boom",
        timestamp=fixed_now(),
        workflow_run_id=7,
        state=WorkflowState.FAILED,
        region_name="max_price",
        screenshot_path="screenshots/error.png",
        metadata=metadata or {"source": "unit"},
    )


class LogExporterTests(unittest.TestCase):
    def test_export_text_logs_to_temporary_directory(self) -> None:
        with TemporaryDirectory() as tmp:
            path = LogExporter(clock=fixed_now).export_text(["one", "two"], tmp)

            self.assertTrue(path.exists())
            self.assertEqual(path.suffix, ".txt")
            self.assertIn("one", path.read_text(encoding="utf-8"))
            self.assertIn("two", path.read_text(encoding="utf-8"))

    def test_export_json_logs_to_temporary_directory(self) -> None:
        with TemporaryDirectory() as tmp:
            path = LogExporter(clock=fixed_now).export_json(["one"], tmp)

            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["logs"], ["one"])
            self.assertEqual(data["exported_at"], fixed_now().isoformat())

    def test_export_includes_workflow_result_summary(self) -> None:
        with TemporaryDirectory() as tmp:
            path = LogExporter(clock=fixed_now).export_json(
                ["done"],
                tmp,
                workflow_result=make_result(),
            )

            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["workflow_result"]["action_type"], "BUY")
            self.assertEqual(data["workflow_result"]["target_price"], 150000)

    def test_export_includes_error_report(self) -> None:
        with TemporaryDirectory() as tmp:
            path = LogExporter(clock=fixed_now).export_json(
                ["failed"],
                tmp,
                error_report=make_error_report(),
            )

            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["error_report"]["error_type"], "ValueError")
            self.assertEqual(data["error_report"]["region_name"], "max_price")

    def test_empty_logs_export_gracefully(self) -> None:
        with TemporaryDirectory() as tmp:
            path = LogExporter(clock=fixed_now).export_text([], tmp)

            self.assertIn("No log entries", path.read_text(encoding="utf-8"))

    def test_parent_directory_is_created(self) -> None:
        with TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "nested" / "exports"

            path = LogExporter(clock=fixed_now).export_json(["one"], output_dir)

            self.assertTrue(path.exists())
            self.assertEqual(path.parent, output_dir)

    def test_existing_file_is_not_overwritten(self) -> None:
        with TemporaryDirectory() as tmp:
            exporter = LogExporter(clock=fixed_now)

            first = exporter.export_json(["one"], tmp)
            second = exporter.export_json(["two"], tmp)

            self.assertNotEqual(first, second)
            self.assertEqual(json.loads(first.read_text(encoding="utf-8"))["logs"], ["one"])
            self.assertEqual(json.loads(second.read_text(encoding="utf-8"))["logs"], ["two"])

    def test_write_failure_raises_clear_log_export_error(self) -> None:
        with TemporaryDirectory() as tmp:
            file_path = Path(tmp) / "not_a_directory"
            file_path.write_text("occupied", encoding="utf-8")

            with self.assertRaises(LogExportError):
                LogExporter(clock=fixed_now).export_json(["one"], file_path)

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}

        with TemporaryDirectory() as tmp:
            path = LogExporter(clock=fixed_now).export_json(["one"], tmp, metadata=metadata)
            metadata["source"] = "changed"
            metadata["nested"]["value"] = 99

            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["metadata"]["source"], "caller")
            self.assertEqual(data["metadata"]["nested"]["value"], 1)

    def test_source_safety_has_no_real_automation_or_capture_dependencies(self) -> None:
        import fc_auto.logging_system.log_exporter as module

        source = inspect.getsource(module)
        forbidden_terms = [
            "pyautogui",
            "pynput",
            "mouse_controller",
            "keyboard_controller",
            "ocr_service",
            "paddle",
            "tesseract",
            "screen_capture",
            "template_matcher",
            "popup_detector",
        ]
        for term in forbidden_terms:
            self.assertNotIn(term, source)


if __name__ == "__main__":
    unittest.main()
