from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fc_auto.automation.safety_controller import SafetyController
from fc_auto.domain.enums import ActionType
from fc_auto.workflow.workflow_context import WorkflowContext
from fc_auto.workflow.workflow_engine import WorkflowEngine, WorkflowEngineResult

try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QComboBox,
        QFormLayout,
        QGroupBox,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QListWidget,
        QMainWindow,
        QPushButton,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent.
    Qt = None
    QComboBox = object  # type: ignore[assignment]
    QFormLayout = object  # type: ignore[assignment]
    QGroupBox = object  # type: ignore[assignment]
    QHBoxLayout = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QLineEdit = object  # type: ignore[assignment]
    QListWidget = object  # type: ignore[assignment]
    QMainWindow = object  # type: ignore[assignment]
    QPushButton = object  # type: ignore[assignment]
    QTextEdit = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    QWidget = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


class MockPriceSource:
    def __init__(self, *, action_type: ActionType) -> None:
        if action_type == ActionType.BUY:
            self._base_price = 140000
            self._current_prices = [140000, 150000]
        else:
            self._base_price = 114000
            self._current_prices = [114000, 110000]

    def read_base_max_price(self, context: WorkflowContext) -> int:
        return self._base_price

    def read_current_max_price(self, context: WorkflowContext) -> int:
        return self._next_price()

    def read_base_min_price(self, context: WorkflowContext) -> int:
        return self._base_price

    def read_current_min_price(self, context: WorkflowContext) -> int:
        return self._next_price()

    def _next_price(self) -> int:
        if not self._current_prices:
            return self._base_price
        return self._current_prices.pop(0)


class MockSubmitter:
    def __init__(self) -> None:
        self.submitted_prices: list[int] = []

    def submit_buy_order(self, context: WorkflowContext, price: int) -> bool:
        self.submitted_prices.append(price)
        return True

    def submit_sell_order(self, context: WorkflowContext, price: int) -> bool:
        self.submitted_prices.append(price)
        return True


@dataclass(frozen=True, slots=True)
class MainWindowInput:
    action_type: ActionType
    player_row: int
    reset_start_expression: str
    reset_end_expression: str
    max_retry: int


if PYSIDE_AVAILABLE:

    class MainWindow(QMainWindow):  # type: ignore[misc]
        def __init__(
            self,
            *,
            workflow_engine: WorkflowEngine | None = None,
            safety_controller: SafetyController | None = None,
        ) -> None:
            super().__init__()
            self.workflow_engine = workflow_engine or WorkflowEngine()
            self.safety_controller = safety_controller or SafetyController()
            self.last_result: WorkflowEngineResult | None = None

            self.setWindowTitle("FC Auto Desktop Automation")
            self.setMinimumSize(760, 560)
            self._build_ui()
            self._connect_signals()
            self._set_idle_state()

        def selected_action_type(self) -> ActionType:
            return ActionType(self.workflow_type_combo.currentText())

        def player_row(self) -> int:
            return self._read_positive_int(self.row_input, "Favorite-list row position")

        def max_retry(self) -> int:
            return self._read_positive_int(self.max_retry_input, "Max retry")

        def reset_start_expression(self) -> str:
            return self.reset_start_input.text().strip()

        def reset_end_expression(self) -> str:
            return self.reset_end_input.text().strip()

        def validate_inputs(self) -> MainWindowInput:
            start_expression = self.reset_start_expression()
            end_expression = self.reset_end_expression()
            if not start_expression:
                raise ValueError("Reset start expression is required.")
            if not end_expression:
                raise ValueError("Reset end expression is required.")
            return MainWindowInput(
                action_type=self.selected_action_type(),
                player_row=self.player_row(),
                reset_start_expression=start_expression,
                reset_end_expression=end_expression,
                max_retry=self.max_retry(),
            )

        def _build_ui(self) -> None:
            central_widget = QWidget()
            root_layout = QVBoxLayout(central_widget)

            self.mode_label = QLabel("MOCK / DRY-RUN MODE")
            self.mode_label.setObjectName("modeLabel")
            self.mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            root_layout.addWidget(self.mode_label)

            config_box = QGroupBox("Mock Workflow Configuration")
            config_layout = QFormLayout(config_box)

            self.workflow_type_combo = QComboBox()
            self.workflow_type_combo.addItems([ActionType.BUY.value, ActionType.SELL.value])
            config_layout.addRow("Workflow type", self.workflow_type_combo)

            self.row_input = QLineEdit("2")
            config_layout.addRow("Favorite-list row", self.row_input)

            self.reset_start_input = QLineEdit("L-40")
            config_layout.addRow("Reset start", self.reset_start_input)

            self.reset_end_input = QLineEdit("C-15")
            config_layout.addRow("Reset end", self.reset_end_input)

            self.max_retry_input = QLineEdit("5")
            config_layout.addRow("Max retry", self.max_retry_input)

            root_layout.addWidget(config_box)

            button_layout = QHBoxLayout()
            self.start_button = QPushButton("Start Mock")
            self.stop_button = QPushButton("Stop")
            button_layout.addWidget(self.start_button)
            button_layout.addWidget(self.stop_button)
            root_layout.addLayout(button_layout)

            status_box = QGroupBox("Status")
            status_layout = QVBoxLayout(status_box)
            self.status_label = QLabel("Ready for mock workflow.")
            self.status_label.setObjectName("statusLabel")
            self.result_summary = QTextEdit()
            self.result_summary.setReadOnly(True)
            self.result_summary.setMinimumHeight(120)
            self.history_list = QListWidget()
            self.history_list.setMinimumHeight(140)
            status_layout.addWidget(self.status_label)
            status_layout.addWidget(self.result_summary)
            status_layout.addWidget(QLabel("State history"))
            status_layout.addWidget(self.history_list)
            root_layout.addWidget(status_box)

            self.setCentralWidget(central_widget)

        def _connect_signals(self) -> None:
            self.start_button.clicked.connect(self._on_start_mock)
            self.stop_button.clicked.connect(self._on_stop_mock)

        def _on_start_mock(self) -> None:
            try:
                user_input = self.validate_inputs()
            except ValueError as exc:
                self._show_validation_error(str(exc))
                return

            self.safety_controller.mark_running(metadata={"mode": "mock"})
            self.status_label.setText("Running mock workflow...")
            self.start_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.result_summary.clear()
            self.history_list.clear()

            context = WorkflowContext(
                action_type=user_input.action_type,
                player_row=user_input.player_row,
                quantity=1,
                reset_start_expression=user_input.reset_start_expression,
                reset_end_expression=user_input.reset_end_expression,
                max_retry=user_input.max_retry,
                metadata={"mode": "mock"},
            )
            result = self.workflow_engine.run(
                context,
                price_source=MockPriceSource(action_type=user_input.action_type),
                submitter=MockSubmitter(),
                metadata={"mode": "mock_ui"},
            )
            self._display_result(result)

        def _on_stop_mock(self) -> None:
            self.safety_controller.stop(metadata={"source": "main_window"})
            self.status_label.setText("Mock workflow stopped by user.")
            self.start_button.setEnabled(True)
            self.stop_button.setEnabled(False)

        def _display_result(self, result: WorkflowEngineResult) -> None:
            self.last_result = result
            self.safety_controller.reset(metadata={"last_status": result.status.value})
            self.status_label.setText(
                f"Mock {result.action_type.value} finished: {result.status.value}"
            )
            self.start_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            self.result_summary.setPlainText(
                "\n".join(
                    (
                        f"Action: {result.action_type.value}",
                        f"Status: {result.status.value}",
                        f"Reason: {self._value_to_text(result.reason)}",
                        f"Attempts: {result.attempts}",
                        f"Last price: {self._value_to_text(result.last_price)}",
                        f"Current price: {self._value_to_text(result.current_price)}",
                        f"Target price: {self._value_to_text(result.target_price)}",
                    )
                )
            )
            for transition in result.state_history:
                self.history_list.addItem(
                    f"{transition.get('from_state')} -> {transition.get('to_state')}"
                )

        def _set_idle_state(self) -> None:
            self.stop_button.setEnabled(False)
            self.result_summary.setPlainText("No mock workflow has run yet.")

        def _show_validation_error(self, message: str) -> None:
            self.status_label.setText(message)
            self.start_button.setEnabled(True)
            self.stop_button.setEnabled(False)

        def _read_positive_int(self, line_edit: QLineEdit, label: str) -> int:
            text = line_edit.text().strip()
            try:
                value = int(text)
            except ValueError as exc:
                raise ValueError(f"{label} must be a positive integer.") from exc
            if value < 1:
                raise ValueError(f"{label} must be greater than or equal to 1.")
            return value

        def _value_to_text(self, value: Any) -> str:
            if value is None:
                return "-"
            if hasattr(value, "value"):
                return str(value.value)
            return str(value)

else:

    class MainWindow:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create MainWindow.") from _PYSIDE_IMPORT_ERROR


def create_main_window(
    *,
    workflow_engine: WorkflowEngine | None = None,
    safety_controller: SafetyController | None = None,
) -> MainWindow:
    return MainWindow(workflow_engine=workflow_engine, safety_controller=safety_controller)
