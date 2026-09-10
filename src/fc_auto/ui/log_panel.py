from __future__ import annotations

from pathlib import Path
from typing import Any, TYPE_CHECKING

from fc_auto.logging_system.log_exporter import LogExporter
from fc_auto.ui.theme import theme_tokens
from fc_auto.ui.widgets.collapsible_card import CollapsibleCard
from fc_auto.ui.widgets.key_value_panel import KeyValuePanel
from fc_auto.ui.widgets.responsive_layout import ResponsiveGrid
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
        QMenu,
        QPushButton,
        QSizePolicy,
        QTextEdit,
        QToolButton,
        QVBoxLayout,
        QWidget,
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
    QMenu = object  # type: ignore[assignment]
    QPushButton = object  # type: ignore[assignment]
    QSizePolicy = object  # type: ignore[assignment]
    QTextEdit = object  # type: ignore[assignment]
    QToolButton = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    QWidget = object  # type: ignore[assignment]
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
        # The files remain the complete audit trail; these limits keep the UI responsive.
        _MAX_VISIBLE_LOG_BLOCKS = 4000
        _MAX_VISIBLE_EVENTS = 2000

        def __init__(self) -> None:
            super().__init__("Live Process Output")
            self.current_command = ""
            self._event_filter = "All"
            self._language = "vi"
            self._theme = "system"
            self._result_code = "EMPTY"
            self._build_live_ui()
            self.set_idle_summary()

        def append_stream(self, text: str, channel: str = "stdout") -> None:
            if not text:
                return
            chunks = text.splitlines(keepends=True) or [text]
            for chunk in chunks:
                severity = self._stream_severity(chunk, channel)
                self.live_log.setTextColor(QColor(self._severity_color(severity)))
                self.live_log.insertPlainText(chunk)
            self.live_log.setTextColor(self.live_log.palette().text().color())
            self.raw_card.set_summary(self._text("Có dữ liệu", "Available"))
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
            if event.event_name in {"SUCCESS", "BUY_SUCCESS", "BUY_WINDOW_READY", "PROFILE_AUTO_DETECTED"}:
                item.setForeground(QColor(self._severity_color("success")))
            elif "LOW_CONFIDENCE" in event.event_name or "TIMEOUT_RECOVERY" in event.event_name:
                item.setForeground(QColor(self._severity_color("warning")))
            elif event.event_name in {"ERROR", "ABORTED", "VERIFICATION_FAILED", "NOT_READY"}:
                item.setForeground(QColor(self._severity_color("error")))
            item.setData(Qt.ItemDataRole.UserRole, self._event_category(event.event_name))
            item.setHidden(not self._event_matches_filter(item.data(Qt.ItemDataRole.UserRole)))
            while self.parsed_events.count() > self._MAX_VISIBLE_EVENTS:
                self.parsed_events.takeItem(0)
            self.parsed_events.scrollToBottom()
            self.events_empty_label.hide()
            self._update_summary_from_event(event)

        def clear_live_logs(self) -> None:
            self.live_log.clear()
            self.parsed_events.clear()
            self.events_empty_label.show()
            self.set_idle_summary()

        def set_command(self, command: str) -> None:
            self.current_command = command
            self.command_preview.setPlainText(command)
            self.command_card.set_summary(self._command_mode(command))
            self.mode_value.setText(self._command_mode(command))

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
            self._set_path_label(self.event_log_path_value, paths.event_log if paths else None)
            self._set_path_label(self.price_log_path_value, paths.price_read_log if paths else None)
            self._set_path_label(
                self.output_json_path_value,
                paths.output_json if paths and paths.output_json is not None else None,
            )
            self.files_card.set_summary(
                paths.event_log.name if paths else self._text("Chưa có log", "No logs yet")
            )

        def set_appearance(self, theme: str) -> None:
            self._theme = theme

        def set_profile(self, profile: Any) -> None:
            profile_id = str(getattr(profile, "profile_id", "unknown"))
            canonical = str(getattr(profile, "canonical_physical_client", "unknown"))
            status = str(getattr(profile, "status", "unknown"))
            if canonical not in {"", "unknown", "-"}:
                friendly = f"{canonical} · {status}"
            elif profile_id not in {"", "unknown"}:
                friendly = f"{profile_id} · {status}"
            else:
                friendly = self._text("Chưa kiểm tra", "Not inspected")
            self.profile_value.setText(friendly)
            self.profile_value.setToolTip(profile_id)

        def set_running(self, running: bool) -> None:
            if running:
                self.prices_value.setText("-")
                self.submit_state_value.setText(self._text("Chưa submit", "Not submitted"))
                self.last_error_value.setText("-")
                self.stop_reason_value.setText("-")
                self.elapsed_value.setText("-")
                self._set_result("RUNNING")

        def finish_run(self, exit_code: int) -> None:
            if self._result_code in {
                "SUCCESS", "WARNING", "FAILED", "ABORTED", "SUBMITTED_NOT_VERIFIED"
            }:
                return
            self._set_result("SUCCESS" if exit_code == 0 else "FAILED")

        def set_error(self, message: str, *, aborted: bool = False) -> None:
            self.last_error_value.setText(message or "-")
            self.last_error_value.setToolTip(message)
            self._set_result("ABORTED" if aborted else "FAILED")

        def set_idle_summary(self) -> None:
            self._set_result("EMPTY")
            for value in (
                self.mode_value,
                self.profile_value,
                self.prices_value,
                self.last_error_value,
                self.stop_reason_value,
                self.elapsed_value,
            ):
                value.setText("-")
            self.submit_state_value.setText(self._text("Chưa submit", "Not submitted"))

        def retranslate_ui(self, language: str) -> None:
            self._language = language if language in {"vi", "en"} else "en"
            vi = self._language == "vi"
            self.setTitle("Nhật ký live" if vi else "Live Logs")
            self.summary_card.set_title(
                "Kết quả lần chạy gần nhất" if vi else "Latest Run Result"
            )
            labels = (
                ("Chế độ", "Kết quả", "Profile", "Giá", "Submit", "Lỗi gần nhất", "Lý do dừng", "Thời gian")
                if vi
                else ("Mode", "Result", "Profile", "Prices", "Submit", "Last error", "Stop reason", "Elapsed / time")
            )
            for index, label in enumerate(labels):
                self.summary_panel.set_label(index, label)
            self.events_card.set_title("Sự kiện" if vi else "Events")
            self.raw_card.set_title("Raw stdout/stderr" if not vi else "stdout/stderr thô")
            self.command_card.set_title("Lệnh" if vi else "Command")
            self.files_card.set_title("Tệp" if vi else "Files")
            self.events_empty_label.setText("Chưa có sự kiện." if vi else "No events yet.")
            self.live_log.setPlaceholderText("Chưa có log." if vi else "No logs yet.")
            self.command_preview.setPlaceholderText(
                "Chưa có lệnh được chuẩn bị." if vi else "No command has been prepared."
            )
            filter_labels = {
                "All": "Tất cả" if vi else "All",
                "Safety": "An toàn" if vi else "Safety",
                "OCR": "OCR",
                "Profile": "Profile",
                "Execute": "Execute",
                "Errors": "Lỗi" if vi else "Errors",
            }
            for key, button in self.filter_buttons.items():
                button.setText(filter_labels[key])
            self.open_latest_log_button.setText(
                "Mở log mới nhất" if vi else "Open Latest Log"
            )
            self.copy_last_error_button.setText(
                "Sao chép lỗi gần nhất" if vi else "Copy Last Error"
            )
            self.open_logs_folder_button.setText(
                "Mở thư mục log" if vi else "Open Logs Folder"
            )
            self.more_button.setText("Thêm" if vi else "More")
            self.more_button.setAccessibleName(
                "Thao tác log khác" if vi else "More log actions"
            )
            self.more_button.setAccessibleDescription(
                "Mở menu các thao tác log ít dùng hơn."
                if vi
                else "Opens less frequently used log operations."
            )
            path_labels = (
                ("Event log", "Log đọc giá", "Kết quả JSON")
                if vi
                else ("Event log", "Price-read log", "Output JSON")
            )
            for field, label in zip(
                (self.event_log_path_value, self.price_log_path_value, self.output_json_path_value),
                path_labels,
            ):
                label_widget = self.paths_form.labelForField(field)
                if label_widget is not None:
                    label_widget.setText(label)
            self._retranslate_overflow_actions()
            self._set_result(self._result_code)

        def save_visible_log(self, path: str | Path) -> Path:
            output = Path(path)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(self.live_log.toPlainText(), encoding="utf-8")
            return output

        def _build_live_ui(self) -> None:
            root = QVBoxLayout(self)
            root.setContentsMargins(8, 8, 8, 8)
            root.setSpacing(8)

            summary_content = QWidget()
            self.mode_value = QLabel("-")
            self.result_value = QLabel("-")
            self.profile_value = QLabel("-")
            self.prices_value = QLabel("-")
            self.submit_state_value = QLabel("-")
            self.last_error_value = QLabel("-")
            self.stop_reason_value = QLabel("-")
            self.elapsed_value = QLabel("-")
            self.summary_panel = KeyValuePanel(
                [
                    ("Mode", self.mode_value),
                    ("Result", self.result_value),
                    ("Profile", self.profile_value),
                    ("Prices", self.prices_value),
                    ("Submit", self.submit_state_value),
                    ("Last error", self.last_error_value),
                    ("Stop reason", self.stop_reason_value),
                    ("Elapsed / time", self.elapsed_value),
                ]
            )
            self.summary_panel.reflow(stacked=False)
            summary_layout = QVBoxLayout(summary_content)
            summary_layout.setContentsMargins(0, 0, 0, 0)
            summary_layout.addWidget(self.summary_panel)
            self.summary_card = CollapsibleCard(
                "Latest Run Result", summary_content, expanded=True, summary="EMPTY"
            )
            root.addWidget(self.summary_card)

            events_content = QWidget()
            events_layout = QVBoxLayout(events_content)
            events_layout.setContentsMargins(0, 0, 0, 0)
            self.events_empty_label = QLabel("No events yet.")
            self.events_empty_label.setObjectName("secondaryText")
            events_layout.addWidget(self.events_empty_label)
            self.command_preview = QTextEdit()
            self.command_preview.setReadOnly(True)
            self.command_preview.setMinimumHeight(52)
            self.live_log = QTextEdit()
            self.live_log.setReadOnly(True)
            self.live_log.setMinimumHeight(96)
            self.live_log.document().setMaximumBlockCount(self._MAX_VISIBLE_LOG_BLOCKS)
            self.filter_buttons: dict[str, QPushButton] = {}
            for name in ("All", "Safety", "OCR", "Profile", "Execute", "Errors"):
                button = QPushButton(name)
                button.setObjectName("secondaryButton")
                button.setCheckable(True)
                button.setAccessibleName(f"Event filter: {name}")
                self.filter_buttons[name] = button
                button.clicked.connect(lambda _checked=False, value=name: self.set_event_filter(value))
            self.filter_buttons["All"].setChecked(True)
            self.filter_grid = ResponsiveGrid(self.filter_buttons.values())
            self.filter_grid.reflow(6)
            events_layout.addWidget(self.filter_grid)
            self.parsed_events = QListWidget()
            self.parsed_events.setMinimumHeight(80)
            self.parsed_events.setAccessibleName("Parsed workflow events")
            self.parsed_events.setAccessibleDescription(
                "Filtered live BUY workflow events; raw event codes are preserved."
            )
            events_layout.addWidget(self.parsed_events)
            self.events_card = CollapsibleCard(
                "Events", events_content, expanded=True, summary="0"
            )
            root.addWidget(self.events_card)

            raw_content = QWidget()
            raw_layout = QVBoxLayout(raw_content)
            raw_layout.setContentsMargins(0, 0, 0, 0)
            self.live_log.setObjectName("rawLogView")
            self.live_log.setAccessibleName("Raw stdout and stderr")
            raw_layout.addWidget(self.live_log)
            self.raw_card = CollapsibleCard(
                "Raw stdout/stderr", raw_content, expanded=False, summary="Empty"
            )
            root.addWidget(self.raw_card)

            command_content = QWidget()
            command_layout = QVBoxLayout(command_content)
            command_layout.setContentsMargins(0, 0, 0, 0)
            self.command_preview.setAccessibleName("Prepared command")
            command_layout.addWidget(self.command_preview)
            self.command_card = CollapsibleCard(
                "Command", command_content, expanded=False, summary="Not prepared"
            )
            root.addWidget(self.command_card)

            files_content = QWidget()
            files_layout = QVBoxLayout(files_content)
            files_layout.setContentsMargins(0, 0, 0, 0)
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
                label.setMinimumWidth(0)
                label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            paths.addRow("Event log", self.event_log_path_value)
            paths.addRow("Price-read log", self.price_log_path_value)
            paths.addRow("Output JSON", self.output_json_path_value)
            self.paths_form = paths
            files_layout.addLayout(paths)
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
            self.primary_actions_grid = ResponsiveGrid(
                [
                    self.open_latest_log_button,
                    self.copy_last_error_button,
                    self.open_logs_folder_button,
                ]
            )
            self.primary_actions_grid.reflow(3)
            files_layout.addWidget(self.primary_actions_grid)
            self.more_button = QToolButton()
            self.more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self.more_menu = QMenu(self.more_button)
            self.more_button.setMenu(self.more_menu)
            self._build_overflow_menu()
            files_layout.addWidget(self.more_button)
            self.files_card = CollapsibleCard(
                "Files", files_content, expanded=True, summary="No logs yet"
            )
            root.addWidget(self.files_card)
            self.clear_live_button.clicked.connect(self.clear_live_logs)
            self.copy_command_button.clicked.connect(self.copy_command)
            self.copy_selected_log_button.clicked.connect(self.copy_selected_log)
            self.copy_last_error_button.clicked.connect(self.copy_last_error)

        def set_event_filter(self, value: str) -> None:
            self._event_filter = value
            for key, button in self.filter_buttons.items():
                button.setChecked(key == value)
            for index in range(self.parsed_events.count()):
                item = self.parsed_events.item(index)
                item.setHidden(not self._event_matches_filter(item.data(Qt.ItemDataRole.UserRole)))

        def reflow(self, width: int) -> None:
            self.summary_panel.reflow(stacked=width < 520)
            self.filter_grid.reflow(2 if width < 360 else 3 if width < 620 else 6)
            self.primary_actions_grid.reflow(1 if width < 360 else 2 if width < 760 else 3)
            self.paths_form.setRowWrapPolicy(
                QFormLayout.RowWrapPolicy.WrapAllRows
                if width < 480
                else QFormLayout.RowWrapPolicy.DontWrapRows
            )

        def _build_overflow_menu(self) -> None:
            for button in (
                self.clear_live_button,
                self.copy_command_button,
                self.copy_selected_log_button,
                self.open_event_log_button,
                self.open_price_log_button,
                self.open_output_json_button,
                self.open_diagnostics_folder_button,
                self.save_visible_log_button,
            ):
                action = self.more_menu.addAction(button.text())
                action.triggered.connect(button.click)
                action.setData(button)

        def _retranslate_overflow_actions(self) -> None:
            vi = self._language == "vi"
            labels = (
                (
                    "Xóa log hiển thị", "Sao chép lệnh", "Sao chép log đã chọn",
                    "Mở event log", "Mở price log", "Mở kết quả JSON",
                    "Mở thư mục diagnostics", "Lưu log đang hiển thị",
                )
                if vi
                else (
                    "Clear Visible Log", "Copy Command", "Copy Selected Log",
                    "Open Event Log", "Open Price Log", "Open Output JSON",
                    "Open Diagnostics Folder", "Save Visible Log",
                )
            )
            for action, label in zip(self.more_menu.actions(), labels):
                action.setText(label)

        def _set_path_label(self, label: QLabel, path: Path | None) -> None:
            label.setText(path.name if path else "-")
            label.setToolTip(str(path) if path else "")
            label.setProperty("fullPath", str(path) if path else "")

        def _update_summary_from_event(self, event: ParsedLiveBuyEvent) -> None:
            metadata = event.metadata
            profile = metadata.get("profile_id")
            if profile:
                self.profile_value.setText(str(profile))
                self.profile_value.setToolTip(str(profile))
            last_price = self._first_value(
                metadata, "LastMaxPrice", "last_max_price", "last_price", "baseline_price"
            )
            current_price = self._first_value(
                metadata, "CurrentMaxPrice", "current_max_price", "current_price", "raw_price"
            )
            if last_price is not None or current_price is not None:
                self.prices_value.setText(
                    f"{last_price if last_price is not None else '-'} → "
                    f"{current_price if current_price is not None else '-'}"
                )
            submitted = self._first_value(metadata, "submission_attempted", "buy_confirm_clicked")
            if submitted is not None:
                self.submit_state_value.setText(
                    self._text("Đã gửi" if bool(submitted) else "Chưa gửi", "Submitted" if bool(submitted) else "Not submitted")
                )
            stop_reason = self._first_value(metadata, "stop_reason", "reason", "final_result")
            if stop_reason is not None:
                self.stop_reason_value.setText(str(stop_reason))
            elapsed = self._first_value(metadata, "elapsed_ms", "elapsed_monitor_ms")
            self.elapsed_value.setText(
                f"{elapsed} ms" if elapsed is not None else event.event_time or self.elapsed_value.text()
            )
            category = self._event_category(event.event_name)
            if category == "Errors":
                self.last_error_value.setText(event.message or event.event_name)
                self.last_error_value.setToolTip(event.raw_line)
            terminal = {
                "SUCCESS": "SUCCESS",
                "BUY_SUCCESS": "SUCCESS",
                "MONITOR_TEST_COMPLETED": "SUCCESS",
                "RESET_PRICE_TEST_COMPLETED": "SUCCESS",
                "SUBMITTED_NOT_VERIFIED": "SUBMITTED_NOT_VERIFIED",
                "VERIFICATION_FAILED": "FAILED",
                "FAILED": "FAILED",
                "ERROR": "FAILED",
                "ABORTED": "ABORTED",
            }.get(event.event_name)
            if terminal:
                self._set_result(terminal)
            elif "WARNING" in event.event_name or "LOW_CONFIDENCE" in event.event_name:
                self._set_result("WARNING")
            self.events_card.set_summary(str(self.parsed_events.count()))

        def _set_result(self, code: str) -> None:
            self._result_code = code
            descriptions = {
                "EMPTY": self._text("Chưa có lần chạy.", "No run yet."),
                "RUNNING": self._text("Đang chạy.", "Running."),
                "SUCCESS": self._text("Hoàn tất thành công.", "Completed successfully."),
                "WARNING": self._text("Hoàn tất với cảnh báo.", "Completed with a warning."),
                "FAILED": self._text("Không thành công.", "Failed."),
                "ABORTED": self._text("Đã dừng an toàn.", "Aborted safely."),
                "SUBMITTED_NOT_VERIFIED": self._text(
                    "Đã submit nhưng chưa xác minh được.", "Submitted but not verified."
                ),
            }
            tone = {
                "SUCCESS": "success", "RUNNING": "running", "WARNING": "warning",
                "FAILED": "danger", "ABORTED": "danger", "SUBMITTED_NOT_VERIFIED": "warning",
            }.get(code, "neutral")
            self.result_value.setText(f"{code} · {descriptions.get(code, code)}")
            self.result_value.setProperty("statusTone", tone)
            self.result_value.style().unpolish(self.result_value)
            self.result_value.style().polish(self.result_value)
            self.summary_card.set_summary(code, tone=tone)

        def _stream_severity(self, text: str, channel: str) -> str:
            upper = text.upper()
            if any(marker in upper for marker in ("ERROR", "ABORTED", "BLOCKED", "FAILED", "TRACEBACK")):
                return "error"
            if any(marker in upper for marker in ("WARNING", "WARN", "LOW_CONFIDENCE", "NOT_READY", "TIMEOUT")):
                return "warning"
            if any(marker in upper for marker in ("SUCCESS", "COMPLETED", "READY", " PASSED", "PASS")):
                return "success"
            if channel == "stderr":
                return "error"
            if any(marker in upper for marker in ("INFO", "STARTED", "RUNNING", "WAITING", "[UI_EVENT]")):
                return "info"
            return "normal"

        def _severity_color(self, severity: str) -> str:
            tokens = theme_tokens(self._theme)
            palettes = {
                "normal": tokens.text_primary,
                "info": tokens.accent,
                "success": tokens.success,
                "warning": tokens.warning,
                "error": tokens.danger,
            }
            return palettes[severity]

        def _command_mode(self, command: str) -> str:
            if "--mode execute" in command:
                return "Execute BUY"
            if "--mode monitor-test" in command:
                return "Monitor-Test"
            if "--mode reset-price-test" in command:
                return "Reset-Price-Test"
            if "check_game_window.py" in command and "--normalize-window" in command:
                return self._text("Chuẩn hóa cửa sổ", "Window Normalize")
            if "inspect_game_geometry.py" in command:
                return self._text("Kiểm tra profile", "Profile Inspect")
            if "benchmark_digit_templates.py" in command:
                return self._text("Benchmark OCR", "OCR Benchmark")
            if "capture_fixed_profile_regions.py" in command:
                return self._text("Chụp chẩn đoán", "Diagnostic Capture")
            return self._text("Chưa chuẩn bị", "Not prepared")

        def _first_value(self, metadata: dict[str, Any], *keys: str) -> Any:
            return next((metadata[key] for key in keys if metadata.get(key) is not None), None)

        def _text(self, vi: str, en: str) -> str:
            return vi if self._language == "vi" else en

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
            if any(marker in text for marker in ("EXECUTE", "SUBMIT", "SUBMISSION", "CONFIRM", "SUCCESS")):
                return "Execute"
            return "All"

else:

    class LiveBuyLogPanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create LiveBuyLogPanel.") from _PYSIDE_IMPORT_ERROR
