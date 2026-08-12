from __future__ import annotations

from typing import Any

try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QCheckBox,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QVBoxLayout,
    )

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent.
    Qt = None
    QCheckBox = object  # type: ignore[assignment]
    QGridLayout = object  # type: ignore[assignment]
    QGroupBox = object  # type: ignore[assignment]
    QHBoxLayout = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QPushButton = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


if PYSIDE_AVAILABLE:

    class ControlPanel(QGroupBox):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__("Mock Controls")
            self._build_ui()
            self.set_idle()

        def _build_ui(self) -> None:
            root_layout = QVBoxLayout(self)

            self.mode_label = QLabel("MOCK / DRY-RUN CONTROLS")
            self.mode_label.setObjectName("controlModeLabel")
            self.mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            root_layout.addWidget(self.mode_label)

            button_layout = QHBoxLayout()
            self.start_button = QPushButton("Start Mock")
            self.pause_button = QPushButton("Pause")
            self.resume_button = QPushButton("Resume")
            self.stop_button = QPushButton("Stop")
            self.emergency_stop_button = QPushButton("Emergency Stop")
            self.reset_button = QPushButton("Reset")
            for button in (
                self.start_button,
                self.pause_button,
                self.resume_button,
                self.stop_button,
                self.emergency_stop_button,
                self.reset_button,
            ):
                button_layout.addWidget(button)
            root_layout.addLayout(button_layout)

        def set_idle(self) -> None:
            self.start_button.setEnabled(True)
            self.pause_button.setEnabled(False)
            self.resume_button.setEnabled(False)
            self.stop_button.setEnabled(False)
            self.emergency_stop_button.setEnabled(True)
            self.reset_button.setEnabled(True)

        def set_running(self) -> None:
            self.start_button.setEnabled(False)
            self.pause_button.setEnabled(True)
            self.resume_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.emergency_stop_button.setEnabled(True)
            self.reset_button.setEnabled(False)

        def set_paused(self) -> None:
            self.start_button.setEnabled(False)
            self.pause_button.setEnabled(False)
            self.resume_button.setEnabled(True)
            self.stop_button.setEnabled(True)
            self.emergency_stop_button.setEnabled(True)
            self.reset_button.setEnabled(False)

        def set_stopped(self) -> None:
            self.start_button.setEnabled(True)
            self.pause_button.setEnabled(False)
            self.resume_button.setEnabled(False)
            self.stop_button.setEnabled(False)
            self.emergency_stop_button.setEnabled(True)
            self.reset_button.setEnabled(True)

        def set_emergency_stopped(self) -> None:
            self.start_button.setEnabled(False)
            self.pause_button.setEnabled(False)
            self.resume_button.setEnabled(False)
            self.stop_button.setEnabled(False)
            self.emergency_stop_button.setEnabled(False)
            self.reset_button.setEnabled(True)

else:

    class ControlPanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create ControlPanel.") from _PYSIDE_IMPORT_ERROR


if PYSIDE_AVAILABLE:

    class LiveBuyControlPanel(QGroupBox):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__("Safety and Controls")
            self._admin_enabled = True
            root = QVBoxLayout(self)
            self.submit_token_status_label = QLabel("Submit tokens: Configured")
            self.submit_token_status_label.setWordWrap(True)
            root.addWidget(self.submit_token_status_label)
            self.submit_token_policy_label = QLabel(
                "CONFIRM_SINGLE_BUY | TRUST_BUY_MAX_PRICE_CLICK"
            )
            self.submit_token_policy_label.setWordWrap(True)
            self.submit_token_policy_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            root.addWidget(self.submit_token_policy_label)
            self.execute_ack_checkbox = QCheckBox()
            self.execute_ack_label = QLabel("I understand this can submit one BUY order.")
            self.execute_ack_label.setWordWrap(True)
            execute_ack_row = QHBoxLayout()
            execute_ack_row.addWidget(self.execute_ack_checkbox)
            execute_ack_row.addWidget(self.execute_ack_label, 1)
            root.addLayout(execute_ack_row)
            self.submit_fast_skip_ack_checkbox = QCheckBox()
            self.submit_fast_skip_ack_label = QLabel(
                "I acknowledge the submit-fast confirm-readiness skip risk."
            )
            self.submit_fast_skip_ack_label.setWordWrap(True)
            submit_ack_row = QHBoxLayout()
            submit_ack_row.addWidget(self.submit_fast_skip_ack_checkbox)
            submit_ack_row.addWidget(self.submit_fast_skip_ack_label, 1)
            root.addLayout(submit_ack_row)
            buttons = QGridLayout()
            self.monitor_button = QPushButton("Run Monitor-Test")
            self.execute_button = QPushButton("Execute BUY")
            self.stop_live_button = QPushButton("Stop")
            self.emergency_stop_live_button = QPushButton("Emergency Stop")
            self.monitor_button.setObjectName("primaryButton")
            self.execute_button.setObjectName("dangerButton")
            self.emergency_stop_live_button.setObjectName("dangerButton")
            self.stop_live_button.setObjectName("secondaryButton")
            buttons.addWidget(self.monitor_button, 0, 0)
            buttons.addWidget(self.execute_button, 1, 0)
            buttons.addWidget(self.stop_live_button, 2, 0)
            buttons.addWidget(self.emergency_stop_live_button, 3, 0)
            root.addLayout(buttons)
            self.safety_note = QLabel(
                "Stop requests terminate the UI-managed process; an action already clicked in the game "
                "cannot be recalled. CLI safety checks remain authoritative."
            )
            self.safety_note.setWordWrap(True)
            root.addWidget(self.safety_note)
            self.execute_ack_checkbox.toggled.connect(self._refresh_execute_enabled)
            self.submit_fast_skip_ack_checkbox.toggled.connect(self._refresh_execute_enabled)
            self.set_live_running(False)

        def _refresh_execute_enabled(self) -> None:
            self.execute_button.setEnabled(
                not self.stop_live_button.isEnabled()
            )

        def set_admin_status(self, enabled: bool) -> None:
            self._admin_enabled = enabled
            self.monitor_button.setEnabled(enabled and not self.stop_live_button.isEnabled())
            self._refresh_execute_enabled()

        def retranslate_ui(self, translator: Any) -> None:
            vietnamese = translator("tab.run") == "Chạy"
            self.monitor_button.setText("Chạy thử" if vietnamese else "Monitor-Test")
            self.execute_button.setText(translator("button.execute"))
            self.stop_live_button.setText(translator("button.stop"))
            self.emergency_stop_live_button.setText(translator("button.emergency_stop"))
            self.submit_token_status_label.setText(
                "Token submit: Đã cấu hình" if vietnamese else "Submit tokens: Configured"
            )
            self.submit_token_policy_label.setText(
                "Chính sách token: CONFIRM_SINGLE_BUY | TRUST_BUY_MAX_PRICE_CLICK\n"
                "Không chỉnh token khi chạy bình thường."
                if vietnamese
                else "Submit token policy: CONFIRM_SINGLE_BUY | TRUST_BUY_MAX_PRICE_CLICK\n"
                "Do not change tokens during normal use."
            )
            self.execute_ack_label.setText(
                "Tôi hiểu thao tác này có thể đặt một lệnh mua thật."
                if vietnamese
                else "I understand this can submit one BUY order."
            )
            self.submit_fast_skip_ack_label.setText(
                "Tôi chấp nhận rủi ro bỏ qua kiểm tra sẵn sàng nút xác nhận."
                if vietnamese
                else "I acknowledge the submit-fast confirm-readiness skip risk."
            )

        def set_live_running(self, running: bool) -> None:
            self.monitor_button.setEnabled(not running and self._admin_enabled)
            self.stop_live_button.setEnabled(running)
            self.emergency_stop_live_button.setEnabled(True)
            self.execute_ack_checkbox.setEnabled(not running)
            self.submit_fast_skip_ack_checkbox.setEnabled(not running)
            self._refresh_execute_enabled()

        def clear_ephemeral_secrets(self) -> None:
            return

else:

    class LiveBuyControlPanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create LiveBuyControlPanel.") from _PYSIDE_IMPORT_ERROR
