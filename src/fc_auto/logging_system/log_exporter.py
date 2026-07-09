from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any, TYPE_CHECKING

from fc_auto.domain.errors import LogExportError
from fc_auto.workflow.workflow_engine import WorkflowEngineResult

if TYPE_CHECKING:
    from fc_auto.logging_system.error_reporter import ErrorReport


class LogExporter:
    def __init__(self, clock: Any | None = None) -> None:
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def export_text(
        self,
        logs: list[str] | tuple[str, ...],
        output_dir: str | Path,
        *,
        workflow_result: WorkflowEngineResult | None = None,
        error_report: "ErrorReport | None" = None,
        metadata: dict[str, Any] | None = None,
        filename_prefix: str = "fc_auto_diagnostics",
    ) -> Path:
        payload = self._build_payload(
            logs,
            workflow_result=workflow_result,
            error_report=error_report,
            metadata=metadata,
        )
        content = self._format_text(payload)
        return self._write_export(output_dir, filename_prefix, "txt", content)

    def export_json(
        self,
        logs: list[str] | tuple[str, ...],
        output_dir: str | Path,
        *,
        workflow_result: WorkflowEngineResult | None = None,
        error_report: "ErrorReport | None" = None,
        metadata: dict[str, Any] | None = None,
        filename_prefix: str = "fc_auto_diagnostics",
    ) -> Path:
        payload = self._build_payload(
            logs,
            workflow_result=workflow_result,
            error_report=error_report,
            metadata=metadata,
        )
        content = json.dumps(payload, indent=2, sort_keys=True)
        return self._write_export(output_dir, filename_prefix, "json", content)

    def _build_payload(
        self,
        logs: list[str] | tuple[str, ...],
        *,
        workflow_result: WorkflowEngineResult | None,
        error_report: "ErrorReport | None",
        metadata: dict[str, Any] | None,
    ) -> dict[str, Any]:
        return {
            "exported_at": self._timestamp().isoformat(),
            "logs": [str(entry) for entry in logs],
            "workflow_result": workflow_result.to_dict() if workflow_result is not None else None,
            "error_report": error_report.to_dict() if error_report is not None else None,
            "metadata": deepcopy(metadata) if metadata else {},
        }

    def _format_text(self, payload: dict[str, Any]) -> str:
        lines = [
            "FC Auto Diagnostic Export",
            f"Exported at: {payload['exported_at']}",
            "",
            "Logs:",
        ]
        log_entries = payload["logs"]
        if log_entries:
            lines.extend(f"- {entry}" for entry in log_entries)
        else:
            lines.append("- No log entries.")

        workflow_result = payload["workflow_result"]
        if workflow_result is not None:
            lines.extend(["", "Workflow result:", json.dumps(workflow_result, indent=2, sort_keys=True)])

        error_report = payload["error_report"]
        if error_report is not None:
            lines.extend(["", "Error report:", json.dumps(error_report, indent=2, sort_keys=True)])

        metadata = payload["metadata"]
        if metadata:
            lines.extend(["", "Metadata:", json.dumps(metadata, indent=2, sort_keys=True)])

        return "\n".join(lines) + "\n"

    def _write_export(self, output_dir: str | Path, filename_prefix: str, extension: str, content: str) -> Path:
        try:
            directory = Path(output_dir)
            directory.mkdir(parents=True, exist_ok=True)
            path = self._unique_path(directory, filename_prefix, extension)
            path.write_text(content, encoding="utf-8")
            return path
        except Exception as exc:
            raise LogExportError(f"Could not export diagnostics: {exc}") from exc

    def _unique_path(self, output_dir: Path, filename_prefix: str, extension: str) -> Path:
        stem = f"{self._safe_slug(filename_prefix)}_{self._timestamp_slug()}"
        candidate = output_dir / f"{stem}.{extension}"
        counter = 1
        while candidate.exists():
            candidate = output_dir / f"{stem}_{counter}.{extension}"
            counter += 1
        return candidate

    def _timestamp(self) -> datetime:
        timestamp = self._clock()
        if timestamp.tzinfo is None:
            return timestamp.replace(tzinfo=timezone.utc)
        return timestamp

    def _timestamp_slug(self) -> str:
        return self._timestamp().strftime("%Y%m%dT%H%M%S%fZ")

    def _safe_slug(self, value: str) -> str:
        slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip()).strip("._-")
        return slug or "fc_auto_diagnostics"
