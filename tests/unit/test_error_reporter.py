from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.capture.screenshot_store import ScreenshotStore, ScreenshotStoreError
from fc_auto.domain.enums import LogLevel, WorkflowState
from fc_auto.logging_system.error_reporter import ErrorReport, ErrorReporter


def fixed_now() -> datetime:
    return datetime(2026, 7, 8, 12, 15, 30, tzinfo=timezone.utc)


def make_frame(metadata: dict[str, object] | None = None) -> ImageFrame:
    return ImageFrame(
        data=bytes(
            (
                0,
                0,
                255,
                255,
                0,
                255,
                0,
                255,
                255,
                0,
                0,
                255,
                255,
                255,
                255,
                255,
            )
        ),
        width=2,
        height=2,
        pixel_format="BGRA",
        timestamp=fixed_now(),
        metadata=metadata or {"source": "unit"},
    )


def raise_value_error() -> None:
    raise ValueError("boom")


class FailingScreenshotStore:
    def save(
        self,
        frame: ImageFrame,
        category: str | None = None,
        workflow_run_id: int | str | None = None,
        region_name: str | None = None,
    ) -> Path:
        raise ScreenshotStoreError("disk full")


class FakeStructuredLogger:
    def __init__(self) -> None:
        self.events: list[dict[str, object]] = []

    def log_event(
        self,
        level: LogLevel,
        message: str,
        event_type: str | None = None,
        workflow_run_id: int | None = None,
        profile_id: int | None = None,
        state: WorkflowState | str | None = None,
        metadata: dict[str, object] | None = None,
    ) -> None:
        self.events.append(
            {
                "level": level,
                "message": message,
                "event_type": event_type,
                "workflow_run_id": workflow_run_id,
                "profile_id": profile_id,
                "state": state,
                "metadata": metadata or {},
            }
        )


class RaisingStructuredLogger:
    def log_event(self, *args: object, **kwargs: object) -> None:
        raise RuntimeError("logger failed")


class ErrorReporterTests(unittest.TestCase):
    def test_create_error_report_from_simple_exception(self) -> None:
        error = ValueError("boom")
        reporter = ErrorReporter(clock=fixed_now)

        report = reporter.report(error)

        self.assertIsInstance(report, ErrorReport)
        self.assertEqual(report.error_type, "ValueError")
        self.assertEqual(report.message, "boom")

    def test_error_type_and_message_are_captured(self) -> None:
        report = ErrorReporter(clock=fixed_now).report(RuntimeError("failed"))

        self.assertEqual(report.error_type, "RuntimeError")
        self.assertEqual(report.message, "failed")

    def test_stack_trace_is_included(self) -> None:
        reporter = ErrorReporter(clock=fixed_now)

        try:
            raise_value_error()
        except ValueError as exc:
            report = reporter.report(exc)

        self.assertIn("ValueError: boom", report.stack_trace)
        self.assertIn("raise_value_error", report.stack_trace)

    def test_timestamp_is_set(self) -> None:
        report = ErrorReporter(clock=fixed_now).report(ValueError("boom"))

        self.assertEqual(report.timestamp, fixed_now())

    def test_workflow_run_id_is_preserved(self) -> None:
        report = ErrorReporter(clock=fixed_now).report(ValueError("boom"), workflow_run_id=42)

        self.assertEqual(report.workflow_run_id, 42)

    def test_state_is_preserved(self) -> None:
        report = ErrorReporter(clock=fixed_now).report(
            ValueError("boom"),
            state=WorkflowState.MONITOR_PRICE,
        )

        self.assertEqual(report.state, "MONITOR_PRICE")

    def test_region_name_is_preserved(self) -> None:
        report = ErrorReporter(clock=fixed_now).report(ValueError("boom"), region_name=" max_price ")

        self.assertEqual(report.region_name, "max_price")

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        report = ErrorReporter(clock=fixed_now).report(ValueError("boom"), metadata=metadata)

        metadata["source"] = "changed"
        metadata["nested"]["value"] = 99
        report.metadata["nested"]["value"] = 2

        self.assertEqual(report.metadata["source"], "caller")
        self.assertEqual(metadata["nested"]["value"], 99)

    def test_screenshot_path_is_preserved_when_provided(self) -> None:
        path = Path("data/screenshots/error.png")
        report = ErrorReporter(clock=fixed_now).report(ValueError("boom"), screenshot_path=path)

        self.assertEqual(report.screenshot_path, path)
        self.assertEqual(report.screenshot_path_str, str(path))

    def test_screenshot_is_saved_when_frame_and_store_are_provided(self) -> None:
        with TemporaryDirectory() as tmp:
            store = ScreenshotStore(tmp, clock=fixed_now)
            reporter = ErrorReporter(screenshot_store=store, clock=fixed_now)

            report = reporter.report(
                ValueError("boom"),
                frame=make_frame(),
                workflow_run_id=7,
                region_name="max_price",
            )

            self.assertIsNotNone(report.screenshot_path)
            self.assertTrue(Path(str(report.screenshot_path)).exists())
            self.assertIn("error", Path(str(report.screenshot_path)).name)
            self.assertIn("run-7", Path(str(report.screenshot_path)).name)
            self.assertIn("max_price", Path(str(report.screenshot_path)).name)

    def test_screenshot_save_failure_does_not_prevent_report_creation(self) -> None:
        reporter = ErrorReporter(
            screenshot_store=FailingScreenshotStore(),  # type: ignore[arg-type]
            clock=fixed_now,
        )

        report = reporter.report(ValueError("boom"), frame=make_frame())

        self.assertEqual(report.error_type, "ValueError")
        self.assertTrue(report.metadata["screenshot_save_failed"])
        self.assertEqual(report.metadata["screenshot_save_error_type"], "ScreenshotStoreError")

    def test_report_serializes_to_dict(self) -> None:
        report = ErrorReporter(clock=fixed_now).report(
            ValueError("boom"),
            workflow_run_id=5,
            state="READ_BASE_PRICE",
            region_name="max_price",
            metadata={"keep": True},
        )

        data = report.to_dict()

        self.assertEqual(data["error_type"], "ValueError")
        self.assertEqual(data["workflow_run_id"], 5)
        self.assertEqual(data["state"], "READ_BASE_PRICE")
        self.assertEqual(data["region_name"], "max_price")
        self.assertEqual(data["metadata"], {"keep": True})

    def test_logger_integration_logs_error_report(self) -> None:
        logger = FakeStructuredLogger()
        reporter = ErrorReporter(structured_logger=logger, clock=fixed_now)  # type: ignore[arg-type]

        reporter.report(
            ValueError("boom"),
            workflow_run_id=8,
            state=WorkflowState.FAILED,
            region_name="max_price",
        )

        self.assertEqual(len(logger.events), 1)
        self.assertEqual(logger.events[0]["level"], LogLevel.ERROR)
        self.assertEqual(logger.events[0]["event_type"], "ErrorReported")
        self.assertEqual(logger.events[0]["workflow_run_id"], 8)
        self.assertEqual(logger.events[0]["state"], "FAILED")
        self.assertEqual(logger.events[0]["metadata"]["error_type"], "ValueError")  # type: ignore[index]

    def test_logger_failure_does_not_prevent_report_creation(self) -> None:
        reporter = ErrorReporter(
            structured_logger=RaisingStructuredLogger(),  # type: ignore[arg-type]
            clock=fixed_now,
        )

        report = reporter.report(ValueError("boom"))

        self.assertEqual(report.error_type, "ValueError")


if __name__ == "__main__":
    unittest.main()
