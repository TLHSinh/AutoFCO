from __future__ import annotations

from typing import Any

try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent.
    Qt = None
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
