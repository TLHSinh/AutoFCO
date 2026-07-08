from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import traceback
from typing import Any

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.capture.screenshot_store import ScreenshotStore, ScreenshotStoreError
from fc_auto.domain.enums import LogLevel, WorkflowState
from fc_auto.domain.errors import ErrorReporterError
from fc_auto.logging_system.structured_logger import StructuredLogger


@dataclass(frozen=True, slots=True)
class ErrorReport:
    error_type: str
    message: str
    stack_trace: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    workflow_run_id: int | None = None
    state: WorkflowState | str | None = None
    region_name: str | None = None
    screenshot_path: str | Path | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.error_type.strip():
            raise ErrorReporterError("Error report type is required.")
        object.__setattr__(self, "error_type", self.error_type.strip())
        object.__setattr__(self, "state", self.state.value if isinstance(self.state, WorkflowState) else self.state)
        object.__setattr__(self, "region_name", self.region_name.strip() if self.region_name else None)
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def screenshot_path_str(self) -> str | None:
        return str(self.screenshot_path) if self.screenshot_path is not None else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "error_type": self.error_type,
            "message": self.message,
            "stack_trace": self.stack_trace,
            "timestamp": self._serialize_timestamp(self.timestamp),
            "workflow_run_id": self.workflow_run_id,
            "state": self.state,
            "region_name": self.region_name,
            "screenshot_path": self.screenshot_path_str,
            "metadata": deepcopy(self.metadata),
        }

    def _serialize_timestamp(self, timestamp: datetime) -> str:
        if timestamp.tzinfo is None:
            return timestamp.replace(tzinfo=timezone.utc).isoformat()
        return timestamp.isoformat()


class ErrorReporter:
    def __init__(
        self,
        screenshot_store: ScreenshotStore | None = None,
        structured_logger: StructuredLogger | None = None,
        clock: Any | None = None,
    ) -> None:
        self.screenshot_store = screenshot_store
        self.structured_logger = structured_logger
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def report(
        self,
        error: BaseException,
        *,
        workflow_run_id: int | None = None,
        state: WorkflowState | str | None = None,
        region_name: str | None = None,
        screenshot_path: str | Path | None = None,
        frame: ImageFrame | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ErrorReport:
        report_metadata = deepcopy(metadata) if metadata else {}
        saved_screenshot_path = screenshot_path

        if frame is not None and self.screenshot_store is not None:
            try:
                saved_screenshot_path = self.screenshot_store.save(
                    frame,
                    category="error",
                    workflow_run_id=workflow_run_id,
                    region_name=region_name,
                )
            except ScreenshotStoreError as exc:
                report_metadata["screenshot_save_failed"] = True
                report_metadata["screenshot_save_error_type"] = type(exc).__name__
                report_metadata["screenshot_save_error"] = str(exc)
            except Exception as exc:
                report_metadata["screenshot_save_failed"] = True
                report_metadata["screenshot_save_error_type"] = type(exc).__name__
                report_metadata["screenshot_save_error"] = str(exc)

        report = ErrorReport(
            error_type=type(error).__name__,
            message=str(error),
            stack_trace=self._stack_trace_for(error),
            timestamp=self._clock(),
            workflow_run_id=workflow_run_id,
            state=state,
            region_name=region_name,
            screenshot_path=saved_screenshot_path,
            metadata=report_metadata,
        )
        self._log_report(report)
        return report

    def _stack_trace_for(self, error: BaseException) -> str:
        if error.__traceback__ is not None:
            return "".join(traceback.format_exception(type(error), error, error.__traceback__))
        return "".join(traceback.format_exception_only(type(error), error))

    def _log_report(self, report: ErrorReport) -> None:
        if self.structured_logger is None:
            return

        try:
            self.structured_logger.log_event(
                level=LogLevel.ERROR,
                message=report.message,
                event_type="ErrorReported",
                workflow_run_id=report.workflow_run_id,
                state=report.state,
                metadata={
                    "error_type": report.error_type,
                    "region_name": report.region_name,
                    "screenshot_path": report.screenshot_path_str,
                    **deepcopy(report.metadata),
                },
            )
        except Exception:
            return
