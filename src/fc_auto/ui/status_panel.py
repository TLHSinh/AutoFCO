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


if PYSIDE_AVAILABLE:
    from fc_auto.ui.live_buy_event_parser import ParsedLiveBuyEvent
    from fc_auto.ui.live_buy_models import UiProfileState

    class LiveBuyStatusPanel(QGroupBox):  # type: ignore[misc]
        _FIELDS = (
            ("workflow_state", "Workflow state"),
            ("safety_state", "Safety state"),
            ("selected_profile", "Selected profile"),
            ("profile_status", "Profile status"),
            ("physical_client", "Physical client"),
            ("ocr_source", "OCR source"),
            ("ocr_threshold", "OCR threshold"),
            ("last_max_price", "Last max price"),
            ("current_max_price", "Current max price"),
            ("reset_detected", "Reset detected"),
            ("max_price_click_count", "Max-price clicks"),
            ("confirm_click_count", "Confirm clicks"),
            ("verification_result", "Verification result"),
            ("order_row_text", "Order row"),
            ("order_row_quantity", "Order quantity"),
            ("stop_reason", "Stop reason"),
            ("last_error", "Last error"),
        )

        def __init__(self) -> None:
            super().__init__("Live BUY Status")
            self._workflow = "buy"
            layout = QFormLayout(self)
            self.values: dict[str, QLabel] = {}
            self.field_labels: dict[str, QLabel] = {}
            for key, label in self._FIELDS:
                value = QLabel("-")
                field_label = QLabel(label)
                value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                value.setWordWrap(True)
                self.values[key] = value
                self.field_labels[key] = field_label
                setattr(self, f"{key}_value", value)
                layout.addRow(field_label, value)
            self.set_idle()

        def retranslate_ui(self, translator: Any) -> None:
            mapping = {
                "workflow_state": "field.workflow_state",
                "safety_state": "field.safety_state",
                "selected_profile": "field.selected_profile",
                "profile_status": "field.profile_status",
                "ocr_threshold": "field.ocr_threshold",
                "last_max_price": "field.last_price",
                "current_max_price": "field.current_price",
                "stop_reason": "field.stop_reason",
                "last_error": "field.last_error",
            }
            for field, key in mapping.items():
                self.field_labels[field].setText(translator(key))
            vietnamese = translator("tab.run") == "Chạy"
            price_kind = "tối thiểu" if self._workflow == "sell" else "tối đa"
            price_kind_en = "Min-price" if self._workflow == "sell" else "Max-price"
            self.field_labels["max_price_click_count"].setText(
                f"Số click giá {price_kind}" if vietnamese else f"{price_kind_en} clicks"
            )

        def set_workflow(self, workflow: str) -> None:
            if workflow not in {"buy", "sell"}:
                raise ValueError("Live workflow must be buy or sell.")
            self._workflow = workflow

        def set_idle(self) -> None:
            for value in self.values.values():
                value.setText("-")
            self.workflow_state_value.setText("IDLE")
            self.safety_state_value.setText("READY")
            self.reset_detected_value.setText("no")
            self.max_price_click_count_value.setText("0")
            self.confirm_click_count_value.setText("0")

        def set_process_running(self) -> None:
            self.workflow_state_value.setText("PROCESS_STARTING")
            self.safety_state_value.setText("CLI_GUARDS_ACTIVE")

        def set_profile(self, profile: UiProfileState) -> None:
            self.selected_profile_value.setText(profile.profile_id)
            self.profile_status_value.setText(profile.status)
            self.physical_client_value.setText(profile.physical_client)
            self.ocr_threshold_value.setText(profile.ocr_threshold)

        def set_emergency_stopped(self) -> None:
            self.workflow_state_value.setText("EMERGENCY_STOPPED")
            self.safety_state_value.setText("EMERGENCY_STOPPED")
            self.stop_reason_value.setText("UI_EMERGENCY_STOP")

        def apply_event(self, event: ParsedLiveBuyEvent) -> None:
            self.workflow_state_value.setText(event.event_name)
            metadata = event.metadata
            mapping = {
                "profile_id": "selected_profile",
                "status": "profile_status",
                "max_price_ocr_source": "ocr_source",
                "min_price_ocr_source": "ocr_source",
                "threshold": "ocr_threshold",
                "LastMaxPrice": "last_max_price",
                "last_max_price": "last_max_price",
                "CurrentMaxPrice": "current_max_price",
                "current_max_price": "current_max_price",
                "LastMinPrice": "last_max_price",
                "last_min_price": "last_max_price",
                "CurrentMinPrice": "current_max_price",
                "current_min_price": "current_max_price",
                "max_price_click_count": "max_price_click_count",
                "min_price_click_count": "max_price_click_count",
                "confirmation_click_count": "confirm_click_count",
                "confirm_click_count": "confirm_click_count",
                "order_row_text": "order_row_text",
                "order_row_quantity": "order_row_quantity",
                "stop_reason": "stop_reason",
            }
            for source, destination in mapping.items():
                if source in metadata:
                    self.values[destination].setText(str(metadata[source]))
            width = metadata.get("physical_client_width")
            height = metadata.get("physical_client_height")
            if width is not None and height is not None:
                self.physical_client_value.setText(f"{width}x{height}")
            if event.event_name == "RESET_DETECTED":
                self.reset_detected_value.setText("yes")
            if event.event_name == "MAX_PRICE_OCR_SOURCE_SELECTED":
                source = metadata.get("source") or metadata.get("max_price_ocr_source")
                if source:
                    self.ocr_source_value.setText(str(source))
            if event.event_name == "MIN_PRICE_OCR_SOURCE_SELECTED":
                source = metadata.get("source") or metadata.get("min_price_ocr_source")
                if source:
                    self.ocr_source_value.setText(str(source))
            if event.event_name in {"SUCCESS", "VERIFICATION_FAILED", "SUBMITTED_NOT_VERIFIED"}:
                self.verification_result_value.setText(event.event_name)
            if event.event_name in {"ERROR", "ABORTED", "NOT_READY"}:
                self.last_error_value.setText(event.message or event.raw_line)
                self.safety_state_value.setText("BLOCKED")
            if event.event_name == "STATUS" and event.status:
                self.verification_result_value.setText(event.status)

else:

    class LiveBuyStatusPanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create LiveBuyStatusPanel.") from _PYSIDE_IMPORT_ERROR
