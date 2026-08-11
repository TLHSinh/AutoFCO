from __future__ import annotations

from pathlib import Path
from typing import Any, TYPE_CHECKING

from fc_auto.logging_system.log_exporter import LogExporter
from fc_auto.workflow.workflow_engine import WorkflowEngineResult

if TYPE_CHECKING:
    from fc_auto.logging_system.error_reporter import ErrorReport

try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import (
        QApplication,
        QFormLayout,
        QGroupBox,
        QGridLayout,
        QHBoxLayout,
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
    QColor = object  # type: ignore[assignment]
    QApplication = object  # type: ignore[assignment]
    QFormLayout = object  # type: ignore[assignment]
    QGroupBox = object  # type: ignore[assignment]
    QGridLayout = object  # type: ignore[assignment]
    QHBoxLayout = object  # type: ignore[assignment]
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
            self.log_exporter = LogExporter()
            self.latest_result: WorkflowEngineResult | None = None
            self.latest_export_path: Path | None = None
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
            self.latest_result = None
            self.latest_export_path = None
            self.export_status_label.clear()

        def set_idle(self) -> None:
            self.clear_logs()
            self.result_summary.setPlainText("No mock workflow has run yet.")

        def display_result(self, result: WorkflowEngineResult) -> None:
            self.latest_result = result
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

        def export_logs_to(
            self,
            output_dir: str | Path,
            *,
            format: str = "json",
            error_report: "ErrorReport | None" = None,
            metadata: dict[str, Any] | None = None,
        ) -> Path:
            export_metadata = {"source": "log_panel", **(metadata or {})}
            if format == "json":
                path = self.log_exporter.export_json(
                    self._collect_log_entries(),
                    output_dir,
                    workflow_result=self.latest_result,
                    error_report=error_report,
                    metadata=export_metadata,
                )
            elif format == "text":
                path = self.log_exporter.export_text(
                    self._collect_log_entries(),
                    output_dir,
                    workflow_result=self.latest_result,
                    error_report=error_report,
                    metadata=export_metadata,
                )
            else:
                raise ValueError("Export format must be 'json' or 'text'.")
            self.latest_export_path = path
            self.export_status_label.setText(f"Exported: {path}")
            return path

        def _build_ui(self) -> None:
            root_layout = QVBoxLayout(self)

            self.mode_label = QLabel("MOCK / DRY-RUN LOGS")
            self.mode_label.setObjectName("logModeLabel")
            self.mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            root_layout.addWidget(self.mode_label)

            self.event_log = QTextEdit()
            self.event_log.setReadOnly(True)
            self.event_log.setMinimumHeight(80)
            root_layout.addWidget(self.event_log)

            self.result_summary = QTextEdit()
            self.result_summary.setReadOnly(True)
            self.result_summary.setMinimumHeight(80)
            root_layout.addWidget(self.result_summary)

            root_layout.addWidget(QLabel("State history"))
            self.history_list = QListWidget()
            self.history_list.setMinimumHeight(80)
            root_layout.addWidget(self.history_list)

            self.clear_button = QPushButton("Clear Logs")
            root_layout.addWidget(self.clear_button)
            self.clear_button.clicked.connect(self.clear_logs)

            self.export_button = QPushButton("Export Logs")
            root_layout.addWidget(self.export_button)
            self.export_button.clicked.connect(self._on_export_logs)

            self.export_status_label = QLabel("")
            self.export_status_label.setWordWrap(True)
            root_layout.addWidget(self.export_status_label)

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

        def _collect_log_entries(self) -> list[str]:
            entries = [
                line.strip()
                for line in self.event_log.toPlainText().splitlines()
                if line.strip()
            ]
            for index in range(self.history_list.count()):
                entries.append(f"History: {self.history_list.item(index).text()}")
            summary = self.result_summary.toPlainText().strip()
            if summary:
                entries.append(f"Summary: {summary}")
            return entries

        def _on_export_logs(self) -> None:
            self.export_logs_to(Path("exports") / "logs", format="json")

else:

    class LogPanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create LogPanel.") from _PYSIDE_IMPORT_ERROR


if PYSIDE_AVAILABLE:
    from fc_auto.ui.live_buy_event_parser import ParsedLiveBuyEvent
    from fc_auto.ui.live_buy_models import UiRunPaths

    class LiveBuyLogPanel(QGroupBox):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__("Live Process Output")
            self.current_command = ""
            self._event_filter = "All"
            self._build_live_ui()

        def append_stream(self, text: str, channel: str = "stdout") -> None:
            if not text:
                return
            color = QColor("#fca5a5") if channel == "stderr" else QColor("#dbeafe")
            self.live_log.setTextColor(color)
            self.live_log.insertPlainText(text)
            self.live_log.setTextColor(QColor("#dbeafe"))
            scrollbar = self.live_log.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())

        def append_event(self, event: ParsedLiveBuyEvent) -> None:
            item_text = event.event_name
            if event.target:
                item_text += f" - {event.target}"
            if event.message:
                item_text += f" - {event.message}"
            self.parsed_events.addItem(item_text)
            item = self.parsed_events.item(self.parsed_events.count() - 1)
            if event.event_name in {"SUCCESS", "BUY_WINDOW_READY", "PROFILE_AUTO_DETECTED"}:
                item.setForeground(QColor("#86efac"))
            elif "LOW_CONFIDENCE" in event.event_name or "TIMEOUT_RECOVERY" in event.event_name:
                item.setForeground(QColor("#facc15"))
            elif event.event_name in {"ERROR", "ABORTED", "VERIFICATION_FAILED", "NOT_READY"}:
                item.setForeground(QColor("#fca5a5"))
            item.setData(Qt.ItemDataRole.UserRole, self._event_category(event.event_name))
            item.setHidden(not self._event_matches_filter(item.data(Qt.ItemDataRole.UserRole)))
            self.parsed_events.scrollToBottom()

        def clear_live_logs(self) -> None:
            self.live_log.clear()
            self.parsed_events.clear()

        def set_command(self, command: str) -> None:
            self.current_command = command
            self.command_preview.setPlainText(command)

        def copy_command(self) -> None:
            QApplication.clipboard().setText(self.current_command)

        def copy_selected_log(self) -> None:
            selected = self.live_log.textCursor().selectedText()
            QApplication.clipboard().setText(selected or self.live_log.toPlainText())

        def copy_last_error(self) -> None:
            lines = [
                line
                for line in self.live_log.toPlainText().splitlines()
                if any(marker in line.upper() for marker in ("ERROR", "ABORTED", "BLOCKED", "FAILED"))
            ]
            QApplication.clipboard().setText(lines[-1] if lines else "")

        def set_run_paths(self, paths: UiRunPaths | None) -> None:
            self.event_log_path_value.setText(str(paths.event_log) if paths else "-")
            self.price_log_path_value.setText(str(paths.price_read_log) if paths else "-")
            self.output_json_path_value.setText(
                str(paths.output_json) if paths and paths.output_json is not None else "-"
            )

        def save_visible_log(self, path: str | Path) -> Path:
            output = Path(path)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(self.live_log.toPlainText(), encoding="utf-8")
            return output

        def _build_live_ui(self) -> None:
            root = QVBoxLayout(self)
            self.command_preview = QTextEdit()
            self.command_preview.setReadOnly(True)
            self.command_preview.setMinimumHeight(52)
            root.addWidget(QLabel("Command preview"))
            root.addWidget(self.command_preview)
            self.live_log = QTextEdit()
            self.live_log.setReadOnly(True)
            self.live_log.setMinimumHeight(96)
            root.addWidget(QLabel("stdout / stderr"))
            root.addWidget(self.live_log)
            filter_row = QHBoxLayout()
            self.filter_buttons: dict[str, QPushButton] = {}
            for name in ("All", "Safety", "OCR", "Profile", "Execute", "Errors"):
                button = QPushButton(name)
                button.setObjectName("secondaryButton")
                self.filter_buttons[name] = button
                filter_row.addWidget(button)
                button.clicked.connect(lambda _checked=False, value=name: self.set_event_filter(value))
            root.addLayout(filter_row)
            self.parsed_events = QListWidget()
            self.parsed_events.setMinimumHeight(80)
            root.addWidget(QLabel("Parsed events"))
            root.addWidget(self.parsed_events)
            paths = QFormLayout()
            self.event_log_path_value = QLabel("-")
            self.price_log_path_value = QLabel("-")
            self.output_json_path_value = QLabel("-")
            for label in (
                self.event_log_path_value,
                self.price_log_path_value,
                self.output_json_path_value,
            ):
                label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                label.setWordWrap(True)
            paths.addRow("Event log", self.event_log_path_value)
            paths.addRow("Price-read log", self.price_log_path_value)
            paths.addRow("Output JSON", self.output_json_path_value)
            root.addLayout(paths)
            buttons = QGridLayout()
            self.clear_live_button = QPushButton("Clear")
            self.copy_command_button = QPushButton("Copy Command")
            self.copy_selected_log_button = QPushButton("Copy Selected Log")
            self.copy_last_error_button = QPushButton("Copy Last Error")
            self.open_event_log_button = QPushButton("Open Event Log")
            self.open_latest_log_button = QPushButton("Open Latest Log")
            self.open_price_log_button = QPushButton("Open Price Log")
            self.open_output_json_button = QPushButton("Open Output JSON")
            self.open_logs_folder_button = QPushButton("Open Logs Folder")
            self.open_diagnostics_folder_button = QPushButton("Open Diagnostics Folder")
            self.save_visible_log_button = QPushButton("Save Visible Log")
            for index, button in enumerate((
                self.clear_live_button,
                self.copy_command_button,
                self.copy_selected_log_button,
                self.copy_last_error_button,
                self.open_event_log_button,
                self.open_latest_log_button,
                self.open_price_log_button,
                self.open_output_json_button,
                self.open_logs_folder_button,
                self.open_diagnostics_folder_button,
                self.save_visible_log_button,
            )):
                row, column = divmod(index, 3)
                buttons.addWidget(button, row, column)
            root.addLayout(buttons)
            self.clear_live_button.clicked.connect(self.clear_live_logs)
            self.copy_command_button.clicked.connect(self.copy_command)
            self.copy_selected_log_button.clicked.connect(self.copy_selected_log)
            self.copy_last_error_button.clicked.connect(self.copy_last_error)

        def set_event_filter(self, value: str) -> None:
            self._event_filter = value
            for index in range(self.parsed_events.count()):
                item = self.parsed_events.item(index)
                item.setHidden(not self._event_matches_filter(item.data(Qt.ItemDataRole.UserRole)))

        def _event_matches_filter(self, category: str) -> bool:
            return self._event_filter == "All" or category == self._event_filter

        def _event_category(self, event_name: str) -> str:
            text = event_name.upper()
            if any(marker in text for marker in ("ERROR", "FAILED", "ABORTED", "TIMEOUT", "BLOCKED")):
                return "Errors"
            if any(marker in text for marker in ("SAFETY", "FOREGROUND", "WINDOW", "GUARD", "CLICK")):
                return "Safety"
            if any(marker in text for marker in ("OCR", "PRICE", "READ", "DIGIT_TEMPLATE")):
                return "OCR"
            if any(marker in text for marker in ("PROFILE", "GEOMETRY")):
                return "Profile"
            if any(marker in text for marker in ("EXECUTE", "SUBMISSION", "CONFIRM", "SUCCESS")):
                return "Execute"
            return "All"

else:

    class LiveBuyLogPanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create LiveBuyLogPanel.") from _PYSIDE_IMPORT_ERROR
