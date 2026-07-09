from __future__ import annotations

from typing import Any

from fc_auto.workflow.workflow_engine import WorkflowEngineResult

try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QGroupBox,
        QLabel,
        QListWidget,
        QPushButton,
        QTextEdit,
        QVBoxLayout,
    )

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent.
    Qt = None
    QGroupBox = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QListWidget = object  # type: ignore[assignment]
    QPushButton = object  # type: ignore[assignment]
    QTextEdit = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


if PYSIDE_AVAILABLE:

    class LogPanel(QGroupBox):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__("Mock Logs")
            self._build_ui()
            self.set_idle()

        def append_event(self, message: str) -> None:
            text = message.strip()
            if not text:
                return
            self.event_log.append(text)
            scrollbar = self.event_log.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())

        def clear_logs(self) -> None:
            self.event_log.clear()
            self.history_list.clear()
            self.result_summary.clear()

        def set_idle(self) -> None:
            self.clear_logs()
            self.result_summary.setPlainText("No mock workflow has run yet.")

        def display_result(self, result: WorkflowEngineResult) -> None:
            self.result_summary.setPlainText(self._format_result_summary(result))
            self.history_list.clear()
            for transition in result.state_history:
                self.history_list.addItem(
                    f"{transition.get('from_state')} -> {transition.get('to_state')}"
                )
            for event in result.events:
                self.append_event(str(event))
            if not result.success:
                self.append_event(f"Mock workflow did not succeed: {self._value_to_text(result.reason)}")

        def _build_ui(self) -> None:
            root_layout = QVBoxLayout(self)

            self.mode_label = QLabel("MOCK / DRY-RUN LOGS")
            self.mode_label.setObjectName("logModeLabel")
            self.mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            root_layout.addWidget(self.mode_label)

            self.event_log = QTextEdit()
            self.event_log.setReadOnly(True)
            self.event_log.setMinimumHeight(120)
            root_layout.addWidget(self.event_log)

            self.result_summary = QTextEdit()
            self.result_summary.setReadOnly(True)
            self.result_summary.setMinimumHeight(110)
            root_layout.addWidget(self.result_summary)

            root_layout.addWidget(QLabel("State history"))
            self.history_list = QListWidget()
            self.history_list.setMinimumHeight(120)
            root_layout.addWidget(self.history_list)

            self.clear_button = QPushButton("Clear Logs")
            root_layout.addWidget(self.clear_button)
            self.clear_button.clicked.connect(self.clear_logs)

        def _format_result_summary(self, result: WorkflowEngineResult) -> str:
            lines = [
                f"Action: {result.action_type.value}",
                f"Status: {result.status.value}",
                f"Reason: {self._value_to_text(result.reason)}",
                f"Attempts: {result.attempts}",
                f"Last price: {self._value_to_text(result.last_price)}",
                f"Current price: {self._value_to_text(result.current_price)}",
                f"Target price: {self._value_to_text(result.target_price)}",
            ]
            if not result.success:
                lines.append("Result: Mock workflow failed or stopped.")
            return "\n".join(lines)

        def _value_to_text(self, value: Any) -> str:
            if value is None:
                return "-"
            if hasattr(value, "value"):
                return str(value.value)
            return str(value)

else:

    class LogPanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create LogPanel.") from _PYSIDE_IMPORT_ERROR
