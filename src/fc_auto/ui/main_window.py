from __future__ import annotations

from pathlib import Path
from typing import Any

from fc_auto.automation.safety_controller import SafetyController
from fc_auto.domain.enums import ActionType
from fc_auto.domain.errors import ActionPlanBuildError, RegionConfigError
from fc_auto.safety.action_plan_builder import SemanticActionPlanBuilder
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.ui.calibration_panel import CalibrationPanel
from fc_auto.ui.config_panel import ConfigPanel, ConfigPanelValues
from fc_auto.ui.control_panel import ControlPanel
from fc_auto.ui.log_panel import LogPanel
from fc_auto.ui.plan_preview_panel import PlanPreviewPanel
from fc_auto.ui.status_panel import StatusPanel
from fc_auto.workflow.workflow_context import WorkflowContext
from fc_auto.workflow.workflow_engine import WorkflowEngine, WorkflowEngineResult

try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtWidgets import QMainWindow, QScrollArea, QTabWidget, QVBoxLayout, QWidget

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent.
    QMainWindow = object  # type: ignore[assignment]
    QScrollArea = object  # type: ignore[assignment]
    QTabWidget = object  # type: ignore[assignment]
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
            self.plan_builder = SemanticActionPlanBuilder()
            self.region_loader = RegionConfigLoader()
            self.region_config_path = Path("configs/regions/fc_online_regions.example.yaml")
            self.last_result: WorkflowEngineResult | None = None

            self.setWindowTitle("FC Auto Desktop Automation")
            self.setMinimumSize(980, 720)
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
            root_layout.setContentsMargins(8, 8, 8, 8)
            root_layout.setSpacing(8)

            self.tabs = QTabWidget()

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

            self.control_panel = ControlPanel()
            self.start_button = self.control_panel.start_button
            self.pause_button = self.control_panel.pause_button
            self.resume_button = self.control_panel.resume_button
            self.stop_button = self.control_panel.stop_button
            self.emergency_stop_button = self.control_panel.emergency_stop_button
            self.reset_button = self.control_panel.reset_button

            self.status_panel = StatusPanel()
            self.status_label = self.status_panel.status_label

            self.calibration_panel = CalibrationPanel()

            self.log_panel = LogPanel()
            self.result_summary = self.log_panel.result_summary
            self.history_list = self.log_panel.history_list
            self.event_log = self.log_panel.event_log

            self.plan_preview_panel = PlanPreviewPanel()
            self.plan_preview_button = self.plan_preview_panel.preview_button

            self._build_run_tab()
            self._build_plan_preview_tab()
            self._build_calibration_tab()
            self._build_logs_tab()

            root_layout.addWidget(self.tabs)

            self.setCentralWidget(central_widget)

        def _build_run_tab(self) -> None:
            self.run_section = QWidget()
            run_layout = QVBoxLayout(self.run_section)
            run_layout.setContentsMargins(10, 10, 10, 10)
            run_layout.setSpacing(10)
            run_layout.addWidget(self.config_panel)
            run_layout.addWidget(self.control_panel)
            run_layout.addWidget(self.status_panel)
            run_layout.addStretch(1)

            self.run_tab = self._scrollable_tab(self.run_section)
            self.tabs.addTab(self.run_tab, "Run")

        def _build_plan_preview_tab(self) -> None:
            self.plan_preview_section = QWidget()
            plan_layout = QVBoxLayout(self.plan_preview_section)
            plan_layout.setContentsMargins(10, 10, 10, 10)
            plan_layout.setSpacing(10)
            plan_layout.addWidget(self.plan_preview_panel)

            self.plan_preview_tab = self._scrollable_tab(self.plan_preview_section)
            self.tabs.addTab(self.plan_preview_tab, "Plan Preview")

        def _build_calibration_tab(self) -> None:
            self.calibration_section = QWidget()
            calibration_layout = QVBoxLayout(self.calibration_section)
            calibration_layout.setContentsMargins(10, 10, 10, 10)
            calibration_layout.setSpacing(10)
            calibration_layout.addWidget(self.calibration_panel)

            self.calibration_tab = self._scrollable_tab(self.calibration_section)
            self.tabs.addTab(self.calibration_tab, "Calibration")

        def _build_logs_tab(self) -> None:
            self.logs_section = QWidget()
            logs_layout = QVBoxLayout(self.logs_section)
            logs_layout.setContentsMargins(10, 10, 10, 10)
            logs_layout.setSpacing(10)
            logs_layout.addWidget(self.log_panel)

            self.logs_tab = self._scrollable_tab(self.logs_section)
            self.tabs.addTab(self.logs_tab, "Logs")

        def _scrollable_tab(self, content: QWidget) -> QScrollArea:
            scroll_area = QScrollArea()
            scroll_area.setWidgetResizable(True)
            scroll_area.setWidget(content)
            return scroll_area

        def _connect_signals(self) -> None:
            self.start_button.clicked.connect(self._on_start_mock)
            self.pause_button.clicked.connect(self._on_pause_mock)
            self.resume_button.clicked.connect(self._on_resume_mock)
            self.stop_button.clicked.connect(self._on_stop_mock)
            self.emergency_stop_button.clicked.connect(self._on_emergency_stop_mock)
            self.reset_button.clicked.connect(self._on_reset_mock)
            self.plan_preview_button.clicked.connect(self._on_preview_plan)

        def _on_start_mock(self) -> None:
            try:
                user_input = self.validate_inputs()
            except ValueError as exc:
                self._show_validation_error(str(exc))
                return

            self.safety_controller.mark_running(metadata={"mode": "mock"})
            self.status_panel.set_running(
                workflow_type=user_input.action_type.value,
                max_retry=user_input.max_retry,
                safety_state=self.safety_controller.state,
            )
            self.control_panel.set_running()
            self.log_panel.clear_logs()
            self.log_panel.append_event(f"Mock {user_input.action_type.value} workflow started.")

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
            self.status_panel.set_paused(safety_state=self.safety_controller.state)
            self.log_panel.append_event("Mock workflow paused.")
            self.control_panel.set_paused()

        def _on_resume_mock(self) -> None:
            self.safety_controller.resume(metadata={"source": "main_window"})
            self.status_panel.set_resumed(safety_state=self.safety_controller.state)
            self.log_panel.append_event("Mock workflow resumed.")
            self.control_panel.set_running()

        def _on_stop_mock(self) -> None:
            self.safety_controller.stop(metadata={"source": "main_window"})
            self.status_panel.set_stopped(
                stop_reason=self.safety_controller.stop_reason,
                safety_state=self.safety_controller.state,
            )
            self.log_panel.append_event("Mock workflow stopped by user.")
            self.control_panel.set_stopped()

        def _on_emergency_stop_mock(self) -> None:
            self.safety_controller.emergency_stop(metadata={"source": "main_window"})
            self.status_panel.set_emergency_stopped(safety_state=self.safety_controller.state)
            self.log_panel.append_event("Emergency stopped in mock mode.")
            self.control_panel.set_emergency_stopped()

        def _on_preview_plan(self) -> None:
            try:
                user_input = self.validate_inputs()
                regions = self.region_loader.load_from_path(self.region_config_path)
                reset_window_expression = (
                    f"{user_input.reset_start_expression} -> {user_input.reset_end_expression}"
                )
                if user_input.action_type == ActionType.BUY:
                    plan = self.plan_builder.build_buy_plan(
                        regions,
                        favorite_row=user_input.player_row,
                        reset_window_expression=reset_window_expression,
                        metadata={"source": "main_window", "config": user_input.to_dict()},
                    )
                else:
                    plan = self.plan_builder.build_sell_plan(
                        regions,
                        favorite_row=user_input.player_row,
                        reset_window_expression=reset_window_expression,
                        metadata={"source": "main_window", "config": user_input.to_dict()},
                    )
            except (ValueError, ActionPlanBuildError, RegionConfigError) as exc:
                self.plan_preview_panel.display_error(str(exc))
                self.log_panel.append_event(f"Plan preview error: {exc}")
                self.status_panel.summary_value.setText("Plan preview failed.")
                return

            self.plan_preview_panel.display_plan(plan)
            self.log_panel.append_event(
                f"Dry-run {plan.workflow_type} plan preview generated with {len(plan.steps)} steps."
            )
            self.status_panel.summary_value.setText("Dry-run plan preview generated.")

        def _on_reset_mock(self) -> None:
            self.safety_controller.reset(metadata={"source": "main_window"})
            self.last_result = None
            self.status_panel.set_idle()
            self.log_panel.set_idle()
            self.plan_preview_panel.clear_preview()
            self.control_panel.set_idle()

        def _display_result(self, result: WorkflowEngineResult) -> None:
            self.last_result = result
            self.safety_controller.reset(metadata={"last_status": result.status.value})
            self.status_panel.display_result(
                result,
                max_retry=self.max_retry(),
                safety_state=self.safety_controller.state,
            )
            self.control_panel.set_stopped()
            self.log_panel.display_result(result)

        def _set_idle_state(self) -> None:
            self.status_panel.set_idle()
            self.control_panel.set_idle()
            self.log_panel.set_idle()

        def _show_validation_error(self, message: str) -> None:
            self.status_panel.summary_value.setText(message)
            self.status_panel.last_error_value.setText(message)
            self.status_panel.workflow_state_value.setText("VALIDATION_ERROR")
            self.log_panel.append_event(f"Validation error: {message}")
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
