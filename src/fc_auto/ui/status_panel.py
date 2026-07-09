from __future__ import annotations

from typing import Any

from fc_auto.workflow.workflow_engine import WorkflowEngineResult

try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QFormLayout, QGroupBox, QLabel

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent.
    Qt = None
    QFormLayout = object  # type: ignore[assignment]
    QGroupBox = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


if PYSIDE_AVAILABLE:

    class StatusPanel(QGroupBox):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__("Mock Status")
            self._build_ui()
            self.set_idle()

        def set_idle(self) -> None:
            self._set_values(
                summary="Ready for mock workflow.",
                workflow_type="none",
                workflow_state="IDLE",
                safety_state="READY",
                attempts="-",
                last_price="-",
                current_price="-",
                target_price="-",
                stop_reason="-",
                last_error="-",
            )

        def set_running(
            self,
            *,
            workflow_type: str,
            max_retry: int | None = None,
            safety_state: Any = "RUNNING",
        ) -> None:
            self._set_values(
                summary="Running mock workflow...",
                workflow_type=workflow_type,
                workflow_state="RUNNING",
                safety_state=self._value_to_text(safety_state),
                attempts=self._format_attempts(0, max_retry),
                last_price="-",
                current_price="-",
                target_price="-",
                stop_reason="-",
                last_error="-",
            )

        def set_paused(self, *, safety_state: Any = "PAUSED") -> None:
            self.summary_value.setText("Mock workflow paused.")
            self.workflow_state_value.setText("PAUSED")
            self.safety_state_value.setText(self._value_to_text(safety_state))

        def set_resumed(self, *, safety_state: Any = "RUNNING") -> None:
            self.summary_value.setText("Mock workflow resumed.")
            self.workflow_state_value.setText("RUNNING")
            self.safety_state_value.setText(self._value_to_text(safety_state))

        def set_stopped(
            self,
            *,
            stop_reason: Any = "USER_STOP",
            safety_state: Any = "STOPPED",
        ) -> None:
            self.summary_value.setText("Mock workflow stopped by user.")
            self.workflow_state_value.setText("STOPPED")
            self.safety_state_value.setText(self._value_to_text(safety_state))
            self.stop_reason_value.setText(self._value_to_text(stop_reason))

        def set_emergency_stopped(self, *, safety_state: Any = "EMERGENCY_STOPPED") -> None:
            self.summary_value.setText("Emergency stopped in mock mode.")
            self.workflow_state_value.setText("EMERGENCY_STOPPED")
            self.safety_state_value.setText(self._value_to_text(safety_state))
            self.stop_reason_value.setText("EMERGENCY_STOP")

        def display_result(
            self,
            result: WorkflowEngineResult,
            *,
            max_retry: int | None = None,
            safety_state: Any = "READY",
        ) -> None:
            self._set_values(
                summary=f"Mock {result.action_type.value} finished: {result.status.value}",
                workflow_type=result.action_type.value,
                workflow_state=result.status.value,
                safety_state=self._value_to_text(safety_state),
                attempts=self._format_attempts(result.attempts, max_retry),
                last_price=self._value_to_text(result.last_price),
                current_price=self._value_to_text(result.current_price),
                target_price=self._value_to_text(result.target_price),
                stop_reason=self._value_to_text(result.reason),
                last_error=self._failure_text(result),
            )

        def _build_ui(self) -> None:
            layout = QFormLayout(self)

            self.mode_label = QLabel("MOCK / DRY-RUN STATUS")
            self.mode_label.setObjectName("statusModeLabel")
            self.mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addRow("Mode", self.mode_label)

            self.summary_value = QLabel()
            self.summary_value.setObjectName("statusLabel")
            layout.addRow("Summary", self.summary_value)

            self.workflow_type_value = QLabel()
            layout.addRow("Workflow type", self.workflow_type_value)

            self.workflow_state_value = QLabel()
            self.status_label = self.summary_value
            layout.addRow("Workflow state", self.workflow_state_value)

            self.safety_state_value = QLabel()
            layout.addRow("Safety state", self.safety_state_value)

            self.attempts_value = QLabel()
            layout.addRow("Attempts", self.attempts_value)

            self.last_price_value = QLabel()
            layout.addRow("Last price", self.last_price_value)

            self.current_price_value = QLabel()
            layout.addRow("Current price", self.current_price_value)

            self.target_price_value = QLabel()
            layout.addRow("Target price", self.target_price_value)

            self.stop_reason_value = QLabel()
            layout.addRow("Stop reason", self.stop_reason_value)

            self.last_error_value = QLabel()
            layout.addRow("Last error", self.last_error_value)

        def _set_values(
            self,
            *,
            summary: str,
            workflow_type: str,
            workflow_state: str,
            safety_state: str,
            attempts: str,
            last_price: str,
            current_price: str,
            target_price: str,
            stop_reason: str,
            last_error: str,
        ) -> None:
            self.summary_value.setText(summary)
            self.workflow_type_value.setText(workflow_type)
            self.workflow_state_value.setText(workflow_state)
            self.safety_state_value.setText(safety_state)
            self.attempts_value.setText(attempts)
            self.last_price_value.setText(last_price)
            self.current_price_value.setText(current_price)
            self.target_price_value.setText(target_price)
            self.stop_reason_value.setText(stop_reason)
            self.last_error_value.setText(last_error)

        def _format_attempts(self, attempts: int | None, max_retry: int | None) -> str:
            attempt_text = self._value_to_text(attempts)
            if max_retry is None:
                return attempt_text
            return f"{attempt_text} / {max_retry}"

        def _failure_text(self, result: WorkflowEngineResult) -> str:
            if result.success:
                return "-"
            metadata_error = result.metadata.get("last_error") or result.metadata.get("error")
            if metadata_error:
                return str(metadata_error)
            return self._value_to_text(result.reason)

        def _value_to_text(self, value: Any) -> str:
            if value is None:
                return "-"
            if hasattr(value, "value"):
                return str(value.value)
            return str(value)

else:

    class StatusPanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create StatusPanel.") from _PYSIDE_IMPORT_ERROR
