from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from fc_auto.domain.enums import ActionType, SpeedMode

try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QComboBox, QFormLayout, QGroupBox, QLabel, QLineEdit

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent.
    Qt = None
    QComboBox = object  # type: ignore[assignment]
    QFormLayout = object  # type: ignore[assignment]
    QGroupBox = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QLineEdit = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


_RESET_EXPRESSION_PATTERN = re.compile(r"^[LC]-[0-5][0-9]$")


@dataclass(frozen=True, slots=True)
class ConfigPanelValues:
    action_type: ActionType
    player_row: int
    quantity: int
    reset_start_expression: str
    reset_end_expression: str
    retry_interval_ms: int
    max_retry: int
    speed_mode: SpeedMode
    mock_mode: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_type": self.action_type.value,
            "player_row": self.player_row,
            "quantity": self.quantity,
            "reset_start_expression": self.reset_start_expression,
            "reset_end_expression": self.reset_end_expression,
            "retry_interval_ms": self.retry_interval_ms,
            "max_retry": self.max_retry,
            "speed_mode": self.speed_mode.value,
            "mock_mode": self.mock_mode,
        }


if PYSIDE_AVAILABLE:

    class ConfigPanel(QGroupBox):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__("Mock Workflow Configuration")
            self._build_ui()

        def selected_action_type(self) -> ActionType:
            return ActionType(self.workflow_type_combo.currentText())

        def player_row(self) -> int:
            return self._read_positive_int(self.row_input, "Favorite-list row position")

        def quantity(self) -> int:
            return self._read_positive_int(self.quantity_input, "Quantity")

        def retry_interval_ms(self) -> int:
            return self._read_non_negative_int(self.retry_interval_input, "Retry interval")

        def max_retry(self) -> int:
            return self._read_positive_int(self.max_retry_input, "Max retry")

        def speed_mode(self) -> SpeedMode:
            return SpeedMode(self.speed_mode_combo.currentText())

        def reset_start_expression(self) -> str:
            return self.reset_start_input.text().strip().upper()

        def reset_end_expression(self) -> str:
            return self.reset_end_input.text().strip().upper()

        def collect_config(self) -> ConfigPanelValues:
            start_expression = self._validate_reset_expression(
                self.reset_start_expression(),
                "Reset start",
            )
            end_expression = self._validate_reset_expression(
                self.reset_end_expression(),
                "Reset end",
            )
            return ConfigPanelValues(
                action_type=self.selected_action_type(),
                player_row=self.player_row(),
                quantity=self.quantity(),
                reset_start_expression=start_expression,
                reset_end_expression=end_expression,
                retry_interval_ms=self.retry_interval_ms(),
                max_retry=self.max_retry(),
                speed_mode=self.speed_mode(),
                mock_mode=True,
            )

        def _build_ui(self) -> None:
            layout = QFormLayout(self)

            self.mode_label = QLabel("MOCK / DRY-RUN MODE")
            self.mode_label.setObjectName("modeLabel")
            self.mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addRow("Mode", self.mode_label)

            self.workflow_type_combo = QComboBox()
            self.workflow_type_combo.addItems([ActionType.BUY.value, ActionType.SELL.value])
            layout.addRow("Workflow type", self.workflow_type_combo)

            self.row_input = QLineEdit("2")
            layout.addRow("Favorite-list row", self.row_input)

            self.quantity_input = QLineEdit("1")
            layout.addRow("Quantity", self.quantity_input)

            self.reset_start_input = QLineEdit("L-40")
            layout.addRow("Reset start", self.reset_start_input)

            self.reset_end_input = QLineEdit("C-15")
            layout.addRow("Reset end", self.reset_end_input)

            self.retry_interval_input = QLineEdit("100")
            layout.addRow("Retry interval ms", self.retry_interval_input)

            self.max_retry_input = QLineEdit("5")
            layout.addRow("Max retry", self.max_retry_input)

            self.speed_mode_combo = QComboBox()
            self.speed_mode_combo.addItems(
                [
                    SpeedMode.SLOW.value,
                    SpeedMode.NORMAL.value,
                    SpeedMode.FAST.value,
                    SpeedMode.SUPER_FAST.value,
                ]
            )
            self.speed_mode_combo.setCurrentText(SpeedMode.NORMAL.value)
            layout.addRow("Speed mode", self.speed_mode_combo)

        def _read_positive_int(self, line_edit: QLineEdit, label: str) -> int:
            value = self._read_int(line_edit, label)
            if value < 1:
                raise ValueError(f"{label} must be greater than or equal to 1.")
            return value

        def _read_non_negative_int(self, line_edit: QLineEdit, label: str) -> int:
            value = self._read_int(line_edit, label)
            if value < 0:
                raise ValueError(f"{label} must be greater than or equal to 0.")
            return value

        def _read_int(self, line_edit: QLineEdit, label: str) -> int:
            text = line_edit.text().strip()
            try:
                return int(text)
            except ValueError as exc:
                raise ValueError(f"{label} must be an integer.") from exc

        def _validate_reset_expression(self, expression: str, label: str) -> str:
            if not expression:
                raise ValueError(f"{label} expression is required.")
            if not _RESET_EXPRESSION_PATTERN.match(expression):
                raise ValueError(f"{label} expression must use format L-40 or C-15.")
            return expression

else:

    class ConfigPanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create ConfigPanel.") from _PYSIDE_IMPORT_ERROR
