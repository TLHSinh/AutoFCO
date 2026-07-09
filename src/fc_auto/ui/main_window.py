from __future__ import annotations

from typing import Any

from fc_auto.automation.safety_controller import SafetyController
from fc_auto.domain.enums import ActionType
from fc_auto.ui.config_panel import ConfigPanel, ConfigPanelValues
from fc_auto.ui.control_panel import ControlPanel
from fc_auto.workflow.workflow_context import WorkflowContext
from fc_auto.workflow.workflow_engine import WorkflowEngine, WorkflowEngineResult

try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtWidgets import QLabel, QListWidget, QMainWindow, QTextEdit, QVBoxLayout, QWidget

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent.
    QLabel = object  # type: ignore[assignment]
    QListWidget = object  # type: ignore[assignment]
    QMainWindow = object  # type: ignore[assignment]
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
            self.setMinimumSize(760, 680)
            self._build_ui()
            self._connect_signals()
            self._set_idle_state()

        def selected_action_type(self) -> ActionType:
            return self.config_panel.selected_action_type()

        def player_row(self) -> int:
            return self.config_panel.player_row()

        def max_retry(self) -> int:
            return self.config_panel.max_retry()

        def reset_start_expression(self) -> str:
            return self.config_panel.reset_start_expression()

        def reset_end_expression(self) -> str:
            return self.config_panel.reset_end_expression()

        def validate_inputs(self) -> ConfigPanelValues:
            return self.config_panel.collect_config()

        def _build_ui(self) -> None:
            central_widget = QWidget()
            root_layout = QVBoxLayout(central_widget)

            self.config_panel = ConfigPanel()
            self.mode_label = self.config_panel.mode_label
            self.workflow_type_combo = self.config_panel.workflow_type_combo
            self.row_input = self.config_panel.row_input
            self.quantity_input = self.config_panel.quantity_input
            self.reset_start_input = self.config_panel.reset_start_input
            self.reset_end_input = self.config_panel.reset_end_input
            self.retry_interval_input = self.config_panel.retry_interval_input
            self.max_retry_input = self.config_panel.max_retry_input
            self.speed_mode_combo = self.config_panel.speed_mode_combo
            root_layout.addWidget(self.config_panel)

            self.control_panel = ControlPanel()
            self.start_button = self.control_panel.start_button
            self.pause_button = self.control_panel.pause_button
            self.resume_button = self.control_panel.resume_button
            self.stop_button = self.control_panel.stop_button
            self.emergency_stop_button = self.control_panel.emergency_stop_button
            self.reset_button = self.control_panel.reset_button
            root_layout.addWidget(self.control_panel)

            self.status_label = QLabel("Ready for mock workflow.")
            self.status_label.setObjectName("statusLabel")
            root_layout.addWidget(self.status_label)

            self.result_summary = QTextEdit()
            self.result_summary.setReadOnly(True)
            self.result_summary.setMinimumHeight(120)
            root_layout.addWidget(self.result_summary)

            root_layout.addWidget(QLabel("State history"))
            self.history_list = QListWidget()
            self.history_list.setMinimumHeight(140)
            root_layout.addWidget(self.history_list)

            self.setCentralWidget(central_widget)

        def _connect_signals(self) -> None:
            self.start_button.clicked.connect(self._on_start_mock)
            self.pause_button.clicked.connect(self._on_pause_mock)
            self.resume_button.clicked.connect(self._on_resume_mock)
            self.stop_button.clicked.connect(self._on_stop_mock)
            self.emergency_stop_button.clicked.connect(self._on_emergency_stop_mock)
            self.reset_button.clicked.connect(self._on_reset_mock)

        def _on_start_mock(self) -> None:
            try:
                user_input = self.validate_inputs()
            except ValueError as exc:
                self._show_validation_error(str(exc))
                return

            self.safety_controller.mark_running(metadata={"mode": "mock"})
            self.status_label.setText("Running mock workflow...")
            self.control_panel.set_running()
            self.result_summary.clear()
            self.history_list.clear()

            context = WorkflowContext(
                action_type=user_input.action_type,
                player_row=user_input.player_row,
                quantity=user_input.quantity,
                reset_start_expression=user_input.reset_start_expression,
                reset_end_expression=user_input.reset_end_expression,
                retry_interval_ms=user_input.retry_interval_ms,
                max_retry=user_input.max_retry,
                speed_mode=user_input.speed_mode,
                metadata={"mode": "mock", "mock_mode": user_input.mock_mode},
            )
            result = self.workflow_engine.run(
                context,
                price_source=MockPriceSource(action_type=user_input.action_type),
                submitter=MockSubmitter(),
                metadata={"mode": "mock_ui", "config": user_input.to_dict()},
            )
            self._display_result(result)

        def _on_pause_mock(self) -> None:
            self.safety_controller.pause(metadata={"source": "main_window"})
            self.status_label.setText("Mock workflow paused.")
            self.control_panel.set_paused()

        def _on_resume_mock(self) -> None:
            self.safety_controller.resume(metadata={"source": "main_window"})
            self.status_label.setText("Mock workflow resumed.")
            self.control_panel.set_running()

        def _on_stop_mock(self) -> None:
            self.safety_controller.stop(metadata={"source": "main_window"})
            self.status_label.setText("Mock workflow stopped by user.")
            self.control_panel.set_stopped()

        def _on_emergency_stop_mock(self) -> None:
            self.safety_controller.emergency_stop(metadata={"source": "main_window"})
            self.status_label.setText("Emergency stopped in mock mode.")
            self.control_panel.set_emergency_stopped()

        def _on_reset_mock(self) -> None:
            self.safety_controller.reset(metadata={"source": "main_window"})
            self.last_result = None
            self.status_label.setText("Ready for mock workflow.")
            self.result_summary.setPlainText("No mock workflow has run yet.")
            self.history_list.clear()
            self.control_panel.set_idle()

        def _display_result(self, result: WorkflowEngineResult) -> None:
            self.last_result = result
            self.safety_controller.reset(metadata={"last_status": result.status.value})
            self.status_label.setText(
                f"Mock {result.action_type.value} finished: {result.status.value}"
            )
            self.control_panel.set_stopped()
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
            self.control_panel.set_idle()
            self.result_summary.setPlainText("No mock workflow has run yet.")

        def _show_validation_error(self, message: str) -> None:
            self.status_label.setText(message)
            self.control_panel.set_idle()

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
