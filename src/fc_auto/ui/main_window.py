
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
from tempfile import gettempdir
from typing import Any, Callable
from uuid import uuid4

from fc_auto.automation.safety_controller import SafetyController
from fc_auto.domain.enums import ActionType
from fc_auto.domain.errors import ActionPlanBuildError, RegionConfigError
from fc_auto.safety.action_plan_builder import SemanticActionPlanBuilder
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.runtime_paths import app_root as runtime_app_root, ensure_portable_runtime_dirs
from fc_auto.ui.calibration_panel import CalibrationPanel
from fc_auto.ui.admin_privileges import (
    build_safe_relaunch_args,
    is_running_as_admin,
    relaunch_as_admin,
)
from fc_auto.ui.config_panel import ConfigPanel, ConfigPanelValues, LiveBuyConfigPanel
from fc_auto.ui.control_panel import ControlPanel, LiveBuyControlPanel
from fc_auto.ui.live_buy_command_builder import BuiltUiCommand, LiveBuyCommandBuilder
from fc_auto.ui.command_launch import preview_command
from fc_auto.ui.live_buy_event_parser import ParsedLiveBuyEvent
from fc_auto.ui.live_buy_models import LiveBuyUiConfig, UiProfileState
from fc_auto.ui.execute_preflight import (
    ExecutePreflightDialog,
    ExecutePreflightResult,
    PREFLIGHT_BLOCKED,
    PREFLIGHT_PASS,
    PREFLIGHT_WARN,
    is_inside_reset_window,
    localized_reason,
    make_preflight_check,
)
from fc_auto.ui.emergency_hotkey import EmergencyHotkeyManager, parse_hotkey
from fc_auto.ui.live_buy_process_runner import LiveBuyProcessRunner
from fc_auto.ui.i18n import translate
from fc_auto.ui.log_panel import LiveBuyLogPanel, LogPanel
from fc_auto.ui.plan_preview_panel import PlanPreviewPanel
from fc_auto.ui.settings_store import SettingsStore
from fc_auto.ui.status_panel import LiveBuyStatusPanel, StatusPanel
from fc_auto.ui.theme import (
    build_app_stylesheet,
    build_theme_preview_stylesheet,
    normalize_theme_id,
    theme_display_ids,
)
from fc_auto.ui.views.run_tab import RunTabView
from fc_auto.ui.window_focus_helper import FocusWindowResult, focus_window_by_title
from fc_auto.ui.widgets.collapsible_card import CollapsibleCard
from fc_auto.ui.widgets.collapsible_section import CollapsibleSection
from fc_auto.ui.widgets.key_value_panel import KeyValuePanel
from fc_auto.ui.widgets.responsive_layout import FormItem, ResponsiveForm, ResponsiveGrid
from fc_auto.workflow.workflow_context import WorkflowContext
from fc_auto.workflow.workflow_engine import WorkflowEngine, WorkflowEngineResult


def extract_last_json_object(text: str) -> dict[str, Any] | None:
    decoder = json.JSONDecoder()
    candidates: list[dict[str, Any]] = []
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            parsed, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            candidates.append(parsed)
    for candidate in reversed(candidates):
        if "status" in candidate and "selected_profile" in candidate:
            return candidate
    return candidates[-1] if candidates else None


def inspect_payload_is_matched(payload: dict[str, Any] | None) -> bool:
    if not isinstance(payload, dict):
        return False
    selected = payload.get("selected_profile")
    return payload.get("status") == "matched" and isinstance(selected, dict)


try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtCore import QEventLoop, QTimer, QUrl, Qt
    from PySide6.QtGui import QDesktopServices, QFont
    from PySide6.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QFileDialog,
        QFormLayout,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QInputDialog,
        QLabel,
        QLineEdit,
        QMainWindow,
        QMessageBox,
        QPushButton,
        QProgressDialog,
        QScrollArea,
        QSizePolicy,
        QTabWidget,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )


    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent.
    QUrl = object  # type: ignore[assignment]
    Qt = object  # type: ignore[assignment]
    QEventLoop = object  # type: ignore[assignment]
    QTimer = object  # type: ignore[assignment]
    QDesktopServices = object  # type: ignore[assignment]
    QFont = object  # type: ignore[assignment]
    QApplication = object  # type: ignore[assignment]
    QCheckBox = object  # type: ignore[assignment]
    QComboBox = object  # type: ignore[assignment]
    QFileDialog = object  # type: ignore[assignment]
    QFormLayout = object  # type: ignore[assignment]
    QGridLayout = object  # type: ignore[assignment]
    QGroupBox = object  # type: ignore[assignment]
    QHBoxLayout = object  # type: ignore[assignment]
    QInputDialog = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QLineEdit = object  # type: ignore[assignment]
    QMainWindow = object  # type: ignore[assignment]
    QMessageBox = object  # type: ignore[assignment]
    QPushButton = object  # type: ignore[assignment]
    QProgressDialog = object  # type: ignore[assignment]
    QScrollArea = object  # type: ignore[assignment]
    QSizePolicy = object  # type: ignore[assignment]
    QTabWidget = object  # type: ignore[assignment]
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
            process_runner: LiveBuyProcessRunner | None = None,
            command_builder: LiveBuyCommandBuilder | None = None,
            settings_store: SettingsStore | None = None,
            admin_checker: Callable[[], bool] | None = None,
            admin_relauncher: Callable[[Path, list[str], Path], bool] | None = None,
            game_focus_helper: Callable[[str], FocusWindowResult] | None = None,
        ) -> None:
            super().__init__()
            self.workflow_engine = workflow_engine or WorkflowEngine()
            self.safety_controller = safety_controller or SafetyController()
            self.plan_builder = SemanticActionPlanBuilder()
            self.region_loader = RegionConfigLoader()
            self.region_config_path = Path("configs/regions/fc_online_regions.example.yaml")
            self.last_result: WorkflowEngineResult | None = None
            self.project_root = runtime_app_root()
            ensure_portable_runtime_dirs(self.project_root)
            if settings_store is not None:
                self.settings_store = settings_store
            elif os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen":
                self.settings_store = SettingsStore(
                    Path(gettempdir()) / f"fc_auto_ui_test_settings_{uuid4().hex}.json"
                )
            else:
                self.settings_store = SettingsStore(
                    self.project_root / "configs/ui/live_buy_ui_settings.json"
                )

            try:
                self.live_config = self.settings_store.load()
            except ValueError:
                self.live_config = LiveBuyUiConfig()
            self.command_builder = command_builder or LiveBuyCommandBuilder()
            self.process_runner = process_runner or LiveBuyProcessRunner(project_root=self.project_root)
            self._admin_checker = admin_checker or is_running_as_admin
            self._admin_relauncher = admin_relauncher or relaunch_as_admin
            self._game_focus_helper = game_focus_helper or focus_window_by_title
            self.admin_enabled = bool(self._admin_checker())
            self.profile_state = UiProfileState()
            self.current_live_command: BuiltUiCommand | None = None
            self.current_process_kind = ""
            self.latest_capture_dir: Path | None = None
            self._restore_after_live_process = False
            self._last_monitor_passed = False
            self._inspect_output_chunks: list[str] = []
            self._show_hotkey_registration_warning = False
            self._smart_execute_active = False
            self._smart_execute_stop_requested = False
            self._smart_execute_stage = "IDLE"
            self._smart_execute_step_states: dict[str, str] = {}
            self._smart_execute_summary = ""
            self._runtime_stage = "IDLE"
            self._runtime_detail = ""
            self._runtime_started_at: datetime | None = None
            self._runtime_elapsed_seconds = 0
            self._runtime_visible_text = ""
            self._runtime_timer = QTimer(self)
            self._runtime_timer.setInterval(500)
            self._runtime_timer.timeout.connect(self._tick_runtime_timer)

            self.setWindowTitle("FC Auto Desktop Automation")
            self.setFont(QFont("Segoe UI", 9))
            self.setMinimumSize(300, 400)
            self._apply_initial_geometry()
            self._build_ui()
            self._apply_theme(self.live_config.theme)
            self._apply_advanced_section_state(self.live_config)
            self.emergency_hotkey_manager = EmergencyHotkeyManager(
                self,
                hotkey=self.live_config.emergency_stop_hotkey,
                enable_global=self.live_config.enable_global_emergency_hotkey,
            )
            self._connect_signals()
            self._set_idle_state()
            self.apply_language(self.live_config.language)
            self._configure_emergency_hotkey(show_warning=False)

        def _apply_initial_geometry(self) -> None:
            width = max(300, int(self.live_config.window_width or 520))
            height = max(400, int(self.live_config.window_height or 760))
            self.resize(width, height)
            if self.live_config.window_x is None or self.live_config.window_y is None:
                return
            x = int(self.live_config.window_x)
            y = int(self.live_config.window_y)
            screen = QApplication.primaryScreen()
            if screen is None:
                self.move(x, y)
                return
            available = screen.availableGeometry()
            max_x = max(available.left(), available.right() - width + 1)
            max_y = max(available.top(), available.bottom() - height + 1)
            self.move(
                min(max(x, available.left()), max_x),
                min(max(y, available.top()), max_y),
            )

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
            self.tabs.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
            self.tabs.tabBar().setUsesScrollButtons(True)
            self.tabs.tabBar().setExpanding(False)
            self.tabs.tabBar().setElideMode(Qt.TextElideMode.ElideRight)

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

            self.live_config_panel = LiveBuyConfigPanel(self.live_config)
            self.live_control_panel = LiveBuyControlPanel()
            self.live_status_panel = LiveBuyStatusPanel()
            self.live_log_panel = LiveBuyLogPanel()
            self._build_live_preparation_controls()

            self._build_run_tab()
            self._build_diagnostics_tab()
            self._build_calibration_tab()
            self._build_logs_tab()
            self._build_settings_tab()

            root_layout.addWidget(self.tabs)

            self.setCentralWidget(central_widget)

        def _build_live_preparation_controls(self) -> None:
            self.live_visibility_combo = QComboBox()
            self.live_visibility_combo.addItem("Ask each time", "ask_each_time")
            self.live_visibility_combo.addItem("Minimize UI before run", "minimize_before_run")
            self.live_visibility_combo.addItem("Keep UI visible", "keep_visible")
            visibility_index = self.live_visibility_combo.findData(
                self.live_config.live_run_ui_visibility_mode
            )
            self.live_visibility_combo.setCurrentIndex(max(0, visibility_index))
            self.remember_visibility_checkbox = QCheckBox("Remember this choice")
            self.remember_visibility_checkbox.setChecked(
                self.live_config.remember_live_run_ui_visibility_choice
            )
            self.minimize_ui_checkbox = QCheckBox("Minimize UI before live run")
            self.restore_ui_checkbox = QCheckBox("Restore UI after live run")
            self.focus_game_checkbox = QCheckBox("Focus FC Online before live run")
            self.countdown_checkbox = QCheckBox("Show countdown before live run")
            self.require_admin_checkbox = QCheckBox("Require Administrator for live runs")
            self.countdown_seconds_input = QLineEdit(str(self.live_config.countdown_seconds))
            for checkbox, checked in (
                (self.minimize_ui_checkbox, self.live_config.minimize_ui_before_live_run),
                (self.restore_ui_checkbox, self.live_config.restore_ui_after_live_run),
                (self.focus_game_checkbox, self.live_config.focus_game_before_live_run),
                (self.countdown_checkbox, self.live_config.countdown_before_live_run),
                (self.require_admin_checkbox, self.live_config.require_admin_for_live_runs),
            ):
                checkbox.setChecked(checked)

        def _add_run_section(
            self,
            key: str,
            title: str,
            content: QWidget,
            *,
            expanded: bool,
        ) -> CollapsibleSection:
            section = CollapsibleSection(title, content, expanded=expanded)
            self.run_sections[key] = section
            section.toggle_button.toggled.connect(
                lambda _checked, _key=key: self._remember_run_section_state(_key)
            )
            self.run_layout.addWidget(section)
            return section

        def _remember_run_section_state(self, _key: str) -> None:
            if hasattr(self, "run_sections"):
                self.live_config.run_section_states = self._section_state_for_save()
                self.live_config.advanced_sections_expanded = dict(
                    self.live_config.run_section_states
                )

        def _section_state_for_save(self) -> dict[str, bool]:
            if hasattr(self, "run_view"):
                return self.run_view.state()
            return {}

        def _set_grid_widgets(self, layout: QGridLayout, widgets: list[QWidget], *, columns: int) -> None:
            for widget in widgets:
                layout.removeWidget(widget)
            for index, widget in enumerate(widgets):
                row, column = divmod(index, max(1, columns))
                layout.addWidget(widget, row, column)

        def _collapse_all_run_sections(self) -> None:
            self.run_view.collapse_all()

        def _expand_basic_run_sections(self) -> None:
            self.run_view.basic_layout()

        def _expand_all_run_sections(self) -> None:
            self.run_view.expand_all()

        def _reset_run_sections(self) -> None:
            self.run_view.reset_layout()

        def _build_run_tab(self) -> None:
            self.run_view = RunTabView(self)
            self.run_section = self.run_view.page
            self.run_layout = self.run_view.layout_root
            self.run_sections = self.run_view.cards
            self.run_tab = self.run_view
            self.tabs.addTab(self.run_tab, "Run")

            # Compatibility aliases remain controller-only; the V2 page menu is the
            # sole persistent Run chrome and every content card can collapse.
            self.collapse_all_button = QPushButton("Collapse all")
            self.expand_basic_button = QPushButton("Basic layout")
            self.expand_all_button = QPushButton("Expand all")
            self.collapse_all_button.clicked.connect(self.run_view.collapse_all)
            self.expand_basic_button.clicked.connect(self.run_view.basic_layout)
            self.expand_all_button.clicked.connect(self.run_view.expand_all)
            for button in (
                self.collapse_all_button,
                self.expand_basic_button,
                self.expand_all_button,
            ):
                button.hide()

        def _build_plan_preview_tab(self) -> None:
            self.plan_preview_section = QWidget()
            plan_layout = QVBoxLayout(self.plan_preview_section)
            plan_layout.setContentsMargins(10, 10, 10, 10)
            plan_layout.setSpacing(10)
            plan_layout.addWidget(self.plan_preview_panel)

            self.plan_preview_tab = self._scrollable_tab(self.plan_preview_section)
            self.tabs.addTab(self.plan_preview_tab, "Plan Preview")

        def _build_diagnostics_tab(self) -> None:
            self.diagnostics_section = QWidget()
            layout = QVBoxLayout(self.diagnostics_section)
            layout.setContentsMargins(8, 8, 8, 8)
            layout.setSpacing(8)

            quick_content = QWidget()
            quick_layout = QVBoxLayout(quick_content)
            quick_layout.setContentsMargins(0, 0, 0, 0)
            self.normalize_window_button = QPushButton("Normalize Window")
            self.inspect_geometry_button = QPushButton("Inspect Geometry")
            self.focus_game_button = QPushButton("Focus Game Window")
            self.benchmark_1920_button = QPushButton("Benchmark OCR 1920")
            self.benchmark_1600_button = QPushButton("Benchmark OCR 1600 conf050")
            self.diagnostics_quick_grid = ResponsiveGrid(
                [
                    self.normalize_window_button,
                    self.inspect_geometry_button,
                    self.focus_game_button,
                    self.benchmark_1920_button,
                    self.benchmark_1600_button,
                ]
            )
            self.diagnostics_quick_grid.reflow(2)
            quick_layout.addWidget(self.diagnostics_quick_grid)
            self.diagnostics_quick_card = CollapsibleCard(
                "Quick Check", quick_content, expanded=True, summary="5 actions"
            )
            layout.addWidget(self.diagnostics_quick_card)

            result_content = QWidget()
            result_layout = QVBoxLayout(result_content)
            result_layout.setContentsMargins(0, 0, 0, 0)
            self.diagnostics_state_label = QLabel("No profile inspection yet.")
            self.diagnostics_state_label.setObjectName("diagnosticState")
            self.diagnostics_state_label.setWordWrap(True)
            self.diagnostics_recommendation_label = QLabel("Run Inspect Profile to begin.")
            self.diagnostics_recommendation_label.setObjectName("secondaryText")
            self.diagnostics_recommendation_label.setWordWrap(True)
            result_layout.addWidget(self.diagnostics_state_label)
            result_layout.addWidget(self.diagnostics_recommendation_label)
            self.allow_unvalidated_diagnostic_checkbox = QCheckBox(
                "Allow unvalidated profile for monitor-test diagnostics only"
            )
            self.allow_unvalidated_diagnostic_checkbox.setAccessibleDescription(
                "Diagnostic Monitor-Test only. Execute remains blocked."
            )
            self.profile_display_values: dict[str, QLabel] = {}
            for key in (
                "physical_client", "canonical_client", "measured_delta", "tolerance",
                "profile_id", "fixed_profile", "digit_template_dir", "status",
                "threshold", "last_inspect", "match",
            ):
                value = QLabel("-")
                value.setWordWrap(True)
                value.setMinimumWidth(0)
                self.profile_display_values[key] = value
            self.diagnostics_match_summary_value = QLabel("-")
            self.diagnostics_raw_reason_value = QLabel("PROFILE_NOT_INSPECTED")
            self.diagnostics_result_panel = KeyValuePanel(
                [
                    ("Profile", self.profile_display_values["canonical_client"]),
                    ("Status", self.profile_display_values["status"]),
                    ("Match", self.diagnostics_match_summary_value),
                    ("Measured", self.profile_display_values["physical_client"]),
                    ("Canonical", self.profile_display_values["canonical_client"]),
                    ("OCR", self.profile_display_values["threshold"]),
                    ("Last inspect", self.profile_display_values["last_inspect"]),
                ]
            )
            self.diagnostics_result_panel.reflow(stacked=False)
            result_layout.addWidget(self.diagnostics_result_panel)
            self.benchmark_result_value = QLabel("Not run")
            self.benchmark_result_value.setWordWrap(True)
            result_layout.addWidget(self.benchmark_result_value)
            self.diagnostics_result_card = CollapsibleCard(
                "Latest Result", result_content, expanded=True, summary="Not inspected"
            )
            layout.addWidget(self.diagnostics_result_card)

            technical_content = QWidget()
            self.diagnostics_technical_panel = KeyValuePanel(
                [
                    ("Profile ID", self.profile_display_values["profile_id"]),
                    ("Fixed profile", self.profile_display_values["fixed_profile"]),
                    ("OCR template directory", self.profile_display_values["digit_template_dir"]),
                    ("Raw timestamp", self.profile_display_values["last_inspect"]),
                    ("Geometry delta", self.profile_display_values["measured_delta"]),
                    ("Allowed tolerance", self.profile_display_values["tolerance"]),
                    ("Full match explanation", self.profile_display_values["match"]),
                    ("Reason code", self.diagnostics_raw_reason_value),
                ]
            )
            technical_layout = QVBoxLayout(technical_content)
            technical_layout.setContentsMargins(0, 0, 0, 0)
            technical_layout.addWidget(self.diagnostics_technical_panel)
            self.diagnostics_technical_panel.reflow(stacked=False)
            self.open_diagnostics_button = QPushButton("Open Diagnostics Folder")
            self.diagnostics_open_logs_button = QPushButton("Open Logs Folder")
            self.diagnostics_folder_grid = ResponsiveGrid(
                [self.diagnostics_open_logs_button, self.open_diagnostics_button]
            )
            self.diagnostics_folder_grid.reflow(2)
            technical_layout.addWidget(self.diagnostics_folder_grid)
            self.diagnostics_technical_card = CollapsibleCard(
                "Technical Details", technical_content, expanded=False, summary="Paths and IDs"
            )
            layout.addWidget(self.diagnostics_technical_card)

            advanced_content = QWidget()
            advanced_layout = QVBoxLayout(advanced_content)
            advanced_layout.setContentsMargins(0, 0, 0, 0)
            self.diagnostics_advanced_notice = QLabel(
                "Monitor-Test diagnostics only. This never permits Execute."
            )
            self.diagnostics_advanced_notice.setWordWrap(True)
            advanced_layout.addWidget(self.diagnostics_advanced_notice)
            advanced_layout.addWidget(self.allow_unvalidated_diagnostic_checkbox)
            self.diagnostics_advanced_card = CollapsibleCard(
                "Advanced Diagnostics", advanced_content, expanded=False, summary="Diagnostic only"
            )
            layout.addWidget(self.diagnostics_advanced_card)
            layout.addStretch(1)
            self.diagnostics_tab = self._scrollable_tab(self.diagnostics_section)
            self.tabs.addTab(self.diagnostics_tab, "Diagnostics")

        def _build_calibration_tab(self) -> None:
            self.calibration_section = QWidget()
            calibration_layout = QVBoxLayout(self.calibration_section)
            calibration_layout.setContentsMargins(10, 10, 10, 10)
            calibration_layout.setSpacing(10)
            calibration_layout.addWidget(self.calibration_panel)
            self.calibration_panel.mode_label.hide()

            self.calibration_tab = self._scrollable_tab(self.calibration_section)
            self.tabs.addTab(self.calibration_tab, "Calibration")

        def _build_logs_tab(self) -> None:
            self.logs_section = QWidget()
            logs_layout = QVBoxLayout(self.logs_section)
            logs_layout.setContentsMargins(10, 10, 10, 10)
            logs_layout.setSpacing(10)
            logs_layout.addWidget(self.log_panel)
            self.log_panel.hide()
            logs_layout.addWidget(self.live_log_panel)

            self.logs_tab = self._scrollable_tab(self.logs_section)
            self.tabs.addTab(self.logs_tab, "Logs")

        def _build_settings_tab(self) -> None:
            self.settings_section = QWidget()
            layout = QVBoxLayout(self.settings_section)
            layout.setContentsMargins(8, 8, 8, 8)
            layout.setSpacing(8)

            appearance_content = QWidget()
            self.language_combo = QComboBox()
            self.language_combo.addItem("Tiếng Việt", "vi")
            self.language_combo.addItem("English", "en")
            language_index = self.language_combo.findData(self.live_config.language)
            self.language_combo.setCurrentIndex(max(0, language_index))
            self.theme_combo = QComboBox()
            for theme_id in theme_display_ids():
                self.theme_combo.addItem(theme_id, theme_id)
            self.live_config.theme = normalize_theme_id(self.live_config.theme)
            theme_index = self.theme_combo.findData(self.live_config.theme)
            self.theme_combo.setCurrentIndex(max(0, theme_index))
            self.settings_appearance_form = ResponsiveForm(
                [
                    FormItem(QLabel("Language"), self.language_combo),
                    FormItem(QLabel("Appearance"), self.theme_combo),
                ]
            )
            appearance_layout = QVBoxLayout(appearance_content)
            appearance_layout.setContentsMargins(0, 0, 0, 0)
            appearance_layout.addWidget(self.settings_appearance_form)
            self.theme_preview_card = QWidget()
            self.theme_preview_card.setObjectName("themePreviewCard")
            preview_layout = QVBoxLayout(self.theme_preview_card)
            preview_layout.setContentsMargins(8, 8, 8, 8)
            preview_layout.setSpacing(6)
            self.theme_preview_title = QLabel("Theme Preview")
            self.theme_preview_title.setObjectName("themePreviewTitle")
            self.theme_preview_caption = QLabel("")
            self.theme_preview_caption.setObjectName("themePreviewCaption")
            self.theme_preview_caption.setWordWrap(True)
            swatch_row = QHBoxLayout()
            swatch_row.setSpacing(5)
            self.theme_preview_swatches: list[QLabel] = []
            for name in (
                "themeSwatchBg",
                "themeSwatchSurface",
                "themeSwatchAccent",
                "themeSwatchSuccess",
                "themeSwatchWarning",
                "themeSwatchDanger",
            ):
                swatch = QLabel("")
                swatch.setObjectName(name)
                swatch.setFixedSize(22, 18)
                swatch.setAccessibleName(name)
                self.theme_preview_swatches.append(swatch)
                swatch_row.addWidget(swatch)
            swatch_row.addStretch(1)
            preview_layout.addWidget(self.theme_preview_title)
            preview_layout.addWidget(self.theme_preview_caption)
            preview_layout.addLayout(swatch_row)
            appearance_layout.addWidget(self.theme_preview_card)
            self._update_theme_preview()
            self.settings_appearance_form.reflow(stacked=False)
            self.settings_appearance_card = CollapsibleCard(
                "Appearance", appearance_content, expanded=True, summary=self.theme_combo.currentText()
            )
            layout.addWidget(self.settings_appearance_card)

            live_content = QWidget()
            live_layout = QVBoxLayout(live_content)
            live_layout.setContentsMargins(0, 0, 0, 0)
            self.settings_live_visibility_combo = QComboBox()
            for index in range(self.live_visibility_combo.count()):
                self.settings_live_visibility_combo.addItem(
                    self.live_visibility_combo.itemText(index), self.live_visibility_combo.itemData(index)
                )
            self.settings_live_visibility_combo.setCurrentIndex(self.live_visibility_combo.currentIndex())
            self.settings_focus_game_checkbox = QCheckBox("Focus FC Online before live run")
            self.settings_focus_game_checkbox.setChecked(self.focus_game_checkbox.isChecked())
            self.settings_countdown_checkbox = QCheckBox("Show countdown before live run")
            self.settings_countdown_checkbox.setChecked(self.countdown_checkbox.isChecked())
            self.settings_countdown_seconds_input = QLineEdit(self.countdown_seconds_input.text())
            self.settings_restore_ui_checkbox = QCheckBox("Restore UI after live run")
            self.settings_restore_ui_checkbox.setChecked(self.restore_ui_checkbox.isChecked())
            self.settings_live_form = ResponsiveForm(
                [
                    FormItem(QLabel("Live-run UI visibility"), self.settings_live_visibility_combo),
                    FormItem(QLabel("Countdown seconds"), self.settings_countdown_seconds_input),
                ]
            )
            self.settings_live_form.reflow(stacked=False)
            live_layout.addWidget(self.settings_live_form)
            live_layout.addWidget(self.settings_focus_game_checkbox)
            live_layout.addWidget(self.settings_countdown_checkbox)
            live_layout.addWidget(self.settings_restore_ui_checkbox)
            self.settings_live_visibility_hint = QLabel(
                "These controls mirror the authoritative Run settings."
            )
            self.settings_live_visibility_hint.setWordWrap(True)
            live_layout.addWidget(self.settings_live_visibility_hint)
            self.settings_live_card = CollapsibleCard(
                "Live Run", live_content, expanded=True, summary=self.settings_live_visibility_combo.currentText()
            )
            layout.addWidget(self.settings_live_card)

            safety_content = QWidget()
            safety_layout = QFormLayout(safety_content)
            self.settings_safety_form = safety_layout
            self.settings_admin_status_badge = QLabel()
            safety_layout.addRow("Administrator", self.settings_admin_status_badge)
            self.restart_admin_button = QPushButton("Restart as Administrator")
            safety_layout.addRow(self.restart_admin_button)
            self.compact_side_panel_button = QPushButton("Compact side panel")
            self.compact_side_panel_button.setProperty("class", "secondaryButton")
            safety_layout.addRow(self.compact_side_panel_button)
            self.global_hotkey_checkbox = QCheckBox("Enable global emergency hotkey")
            self.global_hotkey_checkbox.setChecked(self.live_config.enable_global_emergency_hotkey)
            self.hotkey_value_label = QLabel("")
            self.hotkey_value_label.setWordWrap(True)
            self.change_hotkey_button = QPushButton("Change hotkey")
            safety_layout.addRow(self.global_hotkey_checkbox)
            safety_layout.addRow("Emergency Stop hotkey", self.hotkey_value_label)
            safety_layout.addRow(self.change_hotkey_button)
            self.settings_safety_card = CollapsibleCard(
                "Safety", safety_content, expanded=True, summary=self.live_config.emergency_stop_hotkey
            )
            layout.addWidget(self.settings_safety_card)

            advanced_content = QWidget()
            form = QFormLayout(advanced_content)
            self.settings_advanced_form = form
            self.registry_path_input = QLineEdit(self.live_config.profile_registry)
            self.log_directory_input = QLineEdit(self.live_config.log_directory)
            self.diagnostics_directory_input = QLineEdit(self.live_config.diagnostics_directory)
            form.addRow("Profile registry", self.registry_path_input)
            form.addRow("Log directory", self.log_directory_input)
            form.addRow("Diagnostics directory", self.diagnostics_directory_input)
            self.settings_note = QLabel(
                "Security note"
            )
            self.settings_note.setToolTip(
                "Arming phrases and submit tokens are never saved."
            )
            self.settings_note.setWordWrap(True)
            form.addRow(self.settings_note)
            self.settings_advanced_card = CollapsibleCard(
                "Advanced", advanced_content, expanded=False, summary="Paths"
            )
            layout.addWidget(self.settings_advanced_card)
            buttons = QHBoxLayout()
            self.save_settings_button = QPushButton("Save Settings")
            self.load_settings_button = QPushButton("Reload Settings")
            buttons.addWidget(self.save_settings_button)
            buttons.addWidget(self.load_settings_button)
            layout.addLayout(buttons)
            self.settings_status_label = QLabel("")
            layout.addWidget(self.settings_status_label)
            self.plan_preview_section = QWidget()
            hidden_plan_layout = QVBoxLayout(self.plan_preview_section)
            hidden_plan_layout.addWidget(self.plan_preview_panel)
            self.plan_preview_section.hide()
            layout.addWidget(self.plan_preview_section)
            layout.addStretch(1)
            self.settings_tab = self._scrollable_tab(self.settings_section)
            self.tabs.addTab(self.settings_tab, "Settings")

        def _scrollable_tab(self, content: QWidget) -> QScrollArea:

            scroll_area = QScrollArea()
            scroll_area.setWidgetResizable(True)
            scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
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
            self.live_control_panel.monitor_button.clicked.connect(self._on_run_monitor)
            self.live_control_panel.execute_button.clicked.connect(self._on_execute_buy)
            self.live_control_panel.stop_live_button.clicked.connect(self._on_stop_live)
            self.live_control_panel.emergency_stop_live_button.clicked.connect(
                self._on_emergency_stop_live
            )
            self.normalize_window_button.clicked.connect(self._on_normalize_window)
            self.inspect_geometry_button.clicked.connect(self._on_inspect_geometry)
            self.run_normalize_button.clicked.connect(self.normalize_window_button.click)
            self.run_inspect_button.clicked.connect(self.inspect_geometry_button.click)
            self.focus_game_button.clicked.connect(self._on_focus_game)
            self.run_focus_game_button.clicked.connect(self._on_focus_game)
            self.compact_side_panel_button.clicked.connect(self._on_compact_side_panel)
            self.change_hotkey_button.clicked.connect(self._on_change_hotkey)
            self.global_hotkey_checkbox.toggled.connect(
                lambda _checked: self._configure_emergency_hotkey(show_warning=True)
            )
            self.benchmark_1920_button.clicked.connect(lambda: self._run_benchmark("1920x1080"))
            self.benchmark_1600_button.clicked.connect(lambda: self._run_benchmark("1600x900"))
            self.calibration_panel.capture_favorite_button.clicked.connect(
                lambda: self._run_capture("favorite")
            )
            self.calibration_panel.capture_buy_button.clicked.connect(lambda: self._run_capture("buy"))
            self.calibration_panel.open_capture_folder_button.clicked.connect(
                lambda: self._open_path(self.latest_capture_dir)
            )
            self.open_diagnostics_button.clicked.connect(
                lambda: self._open_path(self.project_root / self.live_config.diagnostics_directory)
            )
            self.diagnostics_open_logs_button.clicked.connect(
                lambda: self._open_path(self.project_root / self.live_config.log_directory)
            )
            self.run_open_logs_button.clicked.connect(
                lambda: self._open_path(self.project_root / self.live_config.log_directory)
            )
            self.run_open_diagnostics_button.clicked.connect(
                lambda: self._open_path(self.project_root / self.live_config.diagnostics_directory)
            )
            self.run_copy_command_button.clicked.connect(self.live_log_panel.copy_command)
            self.run_show_full_command_button.clicked.connect(
                lambda: self.command_preview_section.set_expanded(True)
            )
            self.live_log_panel.open_logs_folder_button.clicked.connect(
                lambda: self._open_path(self.project_root / self.live_config.log_directory)
            )
            self.live_log_panel.open_diagnostics_folder_button.clicked.connect(
                lambda: self._open_path(self.project_root / self.live_config.diagnostics_directory)
            )
            self.live_log_panel.open_event_log_button.clicked.connect(
                lambda: self._open_label_path(self.live_log_panel.event_log_path_value)
            )
            self.live_log_panel.open_latest_log_button.clicked.connect(
                lambda: self._open_label_path(self.live_log_panel.event_log_path_value)
            )
            self.live_log_panel.open_price_log_button.clicked.connect(
                lambda: self._open_label_path(self.live_log_panel.price_log_path_value)
            )
            self.live_log_panel.open_output_json_button.clicked.connect(
                lambda: self._open_label_path(self.live_log_panel.output_json_path_value)
            )
            self.live_log_panel.save_visible_log_button.clicked.connect(self._save_visible_live_log)
            self.save_settings_button.clicked.connect(self._save_live_settings)
            self.load_settings_button.clicked.connect(self._reload_live_settings)
            self.restart_admin_button.clicked.connect(self._on_restart_as_admin)
            self.run_restart_admin_button.clicked.connect(self._on_restart_as_admin)
            self.language_combo.currentIndexChanged.connect(self._on_language_changed)
            self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
            self.live_visibility_combo.currentIndexChanged.connect(self._on_visibility_mode_changed)
            self.settings_live_visibility_combo.currentIndexChanged.connect(
                lambda index: self.live_visibility_combo.setCurrentIndex(index)
            )
            self.live_visibility_combo.currentIndexChanged.connect(
                lambda index: self.settings_live_visibility_combo.setCurrentIndex(index)
            )
            for settings_control, run_control in (
                (self.settings_focus_game_checkbox, self.focus_game_checkbox),
                (self.settings_countdown_checkbox, self.countdown_checkbox),
                (self.settings_restore_ui_checkbox, self.restore_ui_checkbox),
            ):
                settings_control.toggled.connect(run_control.setChecked)
                run_control.toggled.connect(settings_control.setChecked)
            self.settings_countdown_seconds_input.textChanged.connect(
                self.countdown_seconds_input.setText
            )
            self.countdown_seconds_input.textChanged.connect(
                self.settings_countdown_seconds_input.setText
            )
            self.live_control_panel.execute_ack_checkbox.toggled.connect(
                lambda _checked: self._mark_execute_ack_attention("")
            )
            self.live_control_panel.submit_fast_skip_ack_checkbox.toggled.connect(
                lambda _checked: self._mark_execute_ack_attention("")
            )
            self.process_runner.stdout_received.connect(self._on_process_stdout)
            self.process_runner.stderr_received.connect(self._on_process_stderr)
            self.process_runner.event_received.connect(self._on_live_event)
            self.process_runner.running_changed.connect(self._on_live_running_changed)
            self.process_runner.process_finished.connect(self._on_live_process_finished)
            self.process_runner.process_error.connect(self._on_live_process_error)
            self.process_runner.arming_phrase_sent.connect(
                self._on_arming_phrase_sent
            )
            self.process_runner.arming_prompt_detected.connect(
                self._on_arming_prompt_detected
            )

            self.process_runner.emergency_stopped.connect(self._on_live_emergency_stopped)
            self.emergency_hotkey_manager.registered.connect(self._on_emergency_hotkey_registered)
            self.emergency_hotkey_manager.registration_failed.connect(
                self._on_emergency_hotkey_registration_failed
            )
            self.emergency_hotkey_manager.triggered.connect(self._on_emergency_hotkey_triggered)

        def closeEvent(self, event: Any) -> None:
            self._runtime_timer.stop()
            self.emergency_hotkey_manager.unregister()
            try:
                self.live_config = self._collect_live_config()
                self.settings_store.save(self.live_config)
            except (ValueError, OSError) as exc:
                self._append_ui_event("UI_SETTINGS_CLOSE_SAVE_FAILED", reason=str(exc))
            super().closeEvent(event)

        def resizeEvent(self, event: Any) -> None:
            compact = self.width() < 420
            comfortable = 420 <= self.width() < 650
            self.setProperty("layoutMode", "compact" if compact else "comfortable" if comfortable else "dashboard")
            if hasattr(self, "run_sections"):
                self._reflow_run_layout(self.width())
            if hasattr(self, "diagnostics_quick_grid"):
                columns = 1 if self.width() < 480 else 2 if self.width() < 760 else 3
                self.diagnostics_quick_grid.reflow(columns)
                self.diagnostics_folder_grid.reflow(1 if self.width() < 480 else 2)
                stacked = self.width() < 520
                self.diagnostics_result_panel.reflow(stacked=stacked)
                self.diagnostics_technical_panel.reflow(stacked=stacked)
            if hasattr(self, "calibration_panel"):
                self.calibration_panel.reflow(self.width())
            if hasattr(self, "settings_appearance_form"):
                stacked = self.width() < 520
                self.settings_appearance_form.reflow(stacked=stacked)
                self.settings_live_form.reflow(stacked=stacked)
                wrap_policy = (
                    QFormLayout.RowWrapPolicy.WrapAllRows
                    if stacked
                    else QFormLayout.RowWrapPolicy.DontWrapRows
                )
                self.settings_safety_form.setRowWrapPolicy(wrap_policy)
                self.settings_advanced_form.setRowWrapPolicy(wrap_policy)
            if hasattr(self, "live_log_panel"):
                self.live_log_panel.reflow(self.width())
            super().resizeEvent(event)

        def _reflow_run_layout(self, width: int) -> None:
            if hasattr(self, "run_view"):
                self.run_view.reflow(width)
            self._apply_tab_labels_for_width(width)

        def _apply_tab_labels_for_width(self, width: int) -> None:
            if not hasattr(self, "tabs"):
                return
            language = self.live_config.language
            self._compact_tab_labels_active = width < 460
            if width < 460:
                labels = (
                    ("Chạy", "Đo", "Hiệu", "Log", "Cài")
                    if language == "vi"
                    else ("Run", "Diag", "Cal", "Log", "Set")
                )
            else:
                labels = tuple(
                    translate(key, language)
                    for key in (
                        "tab.run",
                        "tab.diagnostics",
                        "tab.calibration",
                        "tab.logs",
                        "tab.settings",
                    )
                )
            for index, label in enumerate(labels):
                if index < self.tabs.count():
                    self.tabs.setTabText(index, label)

        def _runtime_stage_translation_key(self, stage: str) -> str:
            return {
                "IDLE": "runtime.idle",
                "PREPARING": "runtime.preparing",
                "NORMALIZING": "runtime.normalizing",
                "INSPECTING_PROFILE": "runtime.inspecting_profile",
                "PREFLIGHT": "runtime.preflight",
                "WAITING_CONFIRMATION": "runtime.waiting_confirmation",
                "LIVE_PREPARATION": "runtime.live_preparation",
                "EXECUTING_BUY": "runtime.executing_buy",
                "MONITOR_TEST": "runtime.monitor_test",
                "STOPPING": "runtime.stopping",
                "FINISHED": "runtime.finished",
                "FAILED": "runtime.failed",
                "BLOCKED": "runtime.blocked",
                "CANCELLED": "runtime.cancelled",
            }.get(stage, "runtime.idle")

        def _runtime_stage_tone(self, stage: str) -> str:
            if stage == "IDLE":
                return "idle"
            if stage in {
                "PREPARING",
                "NORMALIZING",
                "INSPECTING_PROFILE",
                "PREFLIGHT",
                "WAITING_CONFIRMATION",
                "LIVE_PREPARATION",
            }:
                return "preparing"
            if stage == "EXECUTING_BUY":
                return "executing"
            if stage == "MONITOR_TEST":
                return "monitor"
            if stage == "FINISHED":
                return "success"
            if stage == "STOPPING":
                return "stopping"
            if stage in {"BLOCKED", "CANCELLED"}:
                return "warning"
            return "error"

        def _format_runtime_elapsed(self) -> str:
            seconds = max(0, int(self._runtime_elapsed_seconds))
            if seconds >= 3600:
                hours, remainder = divmod(seconds, 3600)
                minutes, secs = divmod(remainder, 60)
                return f"{hours}:{minutes:02d}:{secs:02d}"
            minutes, secs = divmod(seconds, 60)
            return f"{minutes:02d}:{secs:02d}"

        def _runtime_stage_label(self) -> str:
            return translate(
                self._runtime_stage_translation_key(self._runtime_stage),
                self.live_config.language,
            )

        def _set_runtime_stage(
            self,
            stage: str,
            *,
            detail: str = "",
            start: bool = False,
            terminal: bool = False,
        ) -> None:
            self._runtime_stage = stage
            self._runtime_detail = detail
            if start or (self._runtime_started_at is None and stage not in {"IDLE", "BLOCKED"}):
                self._runtime_started_at = datetime.now().astimezone()
                self._runtime_elapsed_seconds = 0
                self._runtime_timer.start()
            if terminal:
                self._runtime_timer.stop()
                if self._runtime_started_at is not None:
                    delta = datetime.now().astimezone() - self._runtime_started_at
                    self._runtime_elapsed_seconds = max(0, int(delta.total_seconds()))
            if stage == "IDLE":
                self._runtime_timer.stop()
                self._runtime_started_at = None
                self._runtime_elapsed_seconds = 0
                self._runtime_detail = ""
            self._update_runtime_indicator()
            self._apply_runtime_button_state()
            if hasattr(self, "run_view"):
                self.run_view.update_workflow_steps()

        def _tick_runtime_timer(self) -> None:
            if self._runtime_started_at is None:
                return
            delta = datetime.now().astimezone() - self._runtime_started_at
            self._runtime_elapsed_seconds = max(0, int(delta.total_seconds()))
            self._update_runtime_indicator()
            if hasattr(self, "run_view"):
                self.run_view.update_workflow_steps()

        def _update_runtime_indicator(self) -> None:
            if not hasattr(self, "run_view"):
                return
            label = self._runtime_stage_label()
            text = label if self._runtime_stage == "IDLE" else f"{label} · {self._format_runtime_elapsed()}"
            self._runtime_visible_text = text
            started = (
                self._runtime_started_at.isoformat(timespec="seconds")
                if self._runtime_started_at is not None
                else "-"
            )
            tooltip = (
                f"Stage: {self._runtime_stage}\n"
                f"Elapsed: {self._format_runtime_elapsed()}\n"
                f"Started: {started}"
            )
            if self._runtime_detail:
                tooltip += f"\nDetail: {self._runtime_detail}"
            self.run_view.update_runtime_indicator(
                text,
                tooltip,
                self._runtime_stage_tone(self._runtime_stage),
            )

        def _set_button_runtime_state(self, button: QPushButton, state: str) -> None:
            button.setProperty("runtimeState", state)
            button.style().unpolish(button)
            button.style().polish(button)

        def _apply_runtime_button_state(self) -> None:
            if (
                self._runtime_stage in {"IDLE", "FINISHED", "FAILED", "BLOCKED", "CANCELLED"}
                and not self.process_runner.is_running
                and not self._smart_execute_active
            ):
                self.live_control_panel.set_live_running(False)
            execute_button = self.live_control_panel.execute_button
            monitor_button = self.live_control_panel.monitor_button
            if self._runtime_stage == "EXECUTING_BUY":
                execute_button.setText(translate("execute_button.executing", self.live_config.language))
                execute_button.setToolTip(
                    "Lệnh mua thật đang chạy. Nút bị khóa để tránh submit lặp."
                    if self.live_config.language == "vi"
                    else "Execute BUY is running. Button is locked to prevent duplicate submission."
                )
                execute_button.setAccessibleDescription(execute_button.toolTip())
                execute_button.setEnabled(False)
                self._set_button_runtime_state(execute_button, "executing")
            elif self._runtime_stage in {
                "PREPARING",
                "NORMALIZING",
                "INSPECTING_PROFILE",
                "PREFLIGHT",
                "WAITING_CONFIRMATION",
                "LIVE_PREPARATION",
            }:
                execute_button.setText(translate("execute_button.preparing", self.live_config.language))
                execute_button.setToolTip(
                    "Đang chuẩn bị mua thật. Nút bị khóa để tránh chạy trùng."
                    if self.live_config.language == "vi"
                    else "Preparing Execute BUY. Button is locked to prevent duplicate runs."
                )
                execute_button.setAccessibleDescription(execute_button.toolTip())
                execute_button.setEnabled(False)
                self._set_button_runtime_state(execute_button, "preparing")
            else:
                execute_button.setText(translate("button.execute", self.live_config.language))
                execute_button.setToolTip("")
                execute_button.setAccessibleDescription("")
                self._set_button_runtime_state(execute_button, "idle")

            if self._runtime_stage == "MONITOR_TEST":
                monitor_button.setText(translate("monitor_button.running", self.live_config.language))
                monitor_button.setToolTip(
                    "Monitor-Test đang chạy; submit vẫn bị chặn."
                    if self.live_config.language == "vi"
                    else "Monitor-Test is running; submit remains blocked."
                )
                monitor_button.setAccessibleDescription(monitor_button.toolTip())
                monitor_button.setEnabled(False)
                self._set_button_runtime_state(monitor_button, "monitor")
            else:
                monitor_button.setText("Chạy thử" if self.live_config.language == "vi" else "Monitor-Test")
                monitor_button.setToolTip("")
                monitor_button.setAccessibleDescription("")
                self._set_button_runtime_state(monitor_button, "idle")

        def _collect_live_config(self) -> LiveBuyUiConfig:
            config = self.live_config_panel.collect_live_config(self.live_config)
            config.language = str(self.language_combo.currentData() or "vi")
            config.theme = normalize_theme_id(str(self.theme_combo.currentData() or "system"))
            config.profile_registry = self.registry_path_input.text().strip()
            config.log_directory = self.log_directory_input.text().strip()
            config.diagnostics_directory = self.diagnostics_directory_input.text().strip()
            config.live_run_ui_visibility_mode = str(
                self.live_visibility_combo.currentData() or "ask_each_time"
            )
            config.remember_live_run_ui_visibility_choice = (
                self.remember_visibility_checkbox.isChecked()
            )
            config.minimize_ui_before_live_run = (
                config.live_run_ui_visibility_mode == "minimize_before_run"
                or (
                    config.live_run_ui_visibility_mode == "ask_each_time"
                    and self.minimize_ui_checkbox.isChecked()
                )
            )
            config.restore_ui_after_live_run = self.restore_ui_checkbox.isChecked()
            config.focus_game_before_live_run = self.focus_game_checkbox.isChecked()

            config.countdown_before_live_run = self.countdown_checkbox.isChecked()
            config.require_admin_for_live_runs = self.require_admin_checkbox.isChecked()
            config.emergency_stop_hotkey = self.live_config.emergency_stop_hotkey
            config.enable_global_emergency_hotkey = self.global_hotkey_checkbox.isChecked()
            config.compact_mode_preference = True
            config.window_width = max(300, self.width())
            config.window_height = max(400, self.height())
            config.window_x = self.x()
            config.window_y = self.y()
            config.run_section_states = self._section_state_for_save()
            config.advanced_sections_expanded = dict(config.run_section_states)
            try:
                config.countdown_seconds = int(self.countdown_seconds_input.text().strip())
            except ValueError as exc:
                raise ValueError("Countdown seconds must be an integer.") from exc
            config.validate_common()
            return config

        def _on_run_monitor(self) -> None:
            self.current_mode_badge.setText("Mode: Monitor-Test")
            if self.profile_state.last_inspect_time == "never":
                self.live_log_panel.append_stream(
                    "\n[UI] Warning: Inspect Geometry has not run in this UI session.\n",
                    "stderr",
                )
            try:
                config = self._collect_live_config()
                if not self._assert_admin_for_live("monitor", config):
                    return
                config.allow_submit_buy = False
                config.confirm_submit_token = ""
                config.trusted_max_price_click_token = ""
                command = self.command_builder.monitor_test(
                    config,
                    allow_unvalidated_diagnostic=self.allow_unvalidated_diagnostic_checkbox.isChecked(),
                )
            except ValueError as exc:
                self._show_live_error(str(exc))
                return
            self._request_armed_start(
                command,
                warning="Real non-submit clicks will occur. BUY submission remains blocked.",
                kind="monitor",
            )

        def _on_execute_buy(self) -> None:
            self._on_smart_execute_buy()

        def _on_smart_execute_buy(self) -> None:
            self.current_mode_badge.setText("Mode: Execute BUY")
            self._append_ui_event("SMART_EXECUTE_BUTTON_CLICKED")
            self._append_ui_event("SMART_EXECUTE_STARTED")
            self._set_smart_execute_stage(
                "EARLY_CHECK",
                summary=translate("smart_execute.started", self.live_config.language),
                normalize="pending",
                inspect="pending",
                setup="pending",
                monitor="pending",
                execute="pending",
            )
            self._append_ui_event("EXECUTE_BUTTON_CLICKED")
            self._append_ui_event("EXECUTE_PREFLIGHT_STARTED")
            try:
                config = self._collect_live_config()
            except ValueError as exc:
                reason = (
                    "RESET_WINDOW_INVALID"
                    if "Reset window" in str(exc)
                    else "COMMAND_BUILD_FAILED"
                )
                self._append_ui_event("SMART_EXECUTE_EARLY_BLOCKED", reason_code=reason)
                self._show_execute_blocked(reason, str(exc))
                self._set_runtime_stage("BLOCKED", detail=reason, terminal=True)
                self._finish_smart_execute("FAILED")
                return
            config.allow_submit_buy = True
            config.confirm_submit_token = ""
            config.trusted_max_price_click_token = ""
            early_preflight = self._build_smart_execute_early_preflight(config)
            self._log_execute_preflight(early_preflight)
            if not early_preflight.can_continue:
                reason = early_preflight.primary_block_reason
                self._append_ui_event("SMART_EXECUTE_EARLY_BLOCKED", reason_code=reason)
                self._show_execute_blocked(reason, localized_reason(reason, config.language))
                self._set_smart_execute_stage(
                    "FAILED",
                    summary=f"Execute blocked: {reason}",
                    execute="blocked",
                )
                self._set_runtime_stage("BLOCKED", detail=reason, terminal=True)
                self._finish_smart_execute("FAILED", keep_steps=True)
                return
            self._smart_execute_active = True
            self._smart_execute_stop_requested = False
            self._set_smart_execute_controls_enabled(False)
            if not self._start_smart_execute_normalize(config):
                self._finish_smart_execute("FAILED")
                return

        def _build_smart_execute_early_preflight(
            self, config: LiveBuyUiConfig
        ) -> ExecutePreflightResult:
            language = config.language
            checks = [
                make_preflight_check(
                    "admin",
                    PREFLIGHT_PASS if self.admin_enabled else PREFLIGHT_BLOCKED,
                    "PASS" if self.admin_enabled else "ADMIN_REQUIRED_NOT_ELEVATED",
                    language,
                    message="OK" if self.admin_enabled else None,
                ),
                make_preflight_check(
                    "favorite_row",
                    PREFLIGHT_PASS if 1 <= config.favorite_row_index <= 14 else PREFLIGHT_BLOCKED,
                    "PASS" if 1 <= config.favorite_row_index <= 14 else "FAVORITE_ROW_INVALID",
                    language,
                    message=(
                        f"favorite.player_row_{config.favorite_row_index:02d}"
                        if 1 <= config.favorite_row_index <= 14
                        else None
                    ),
                ),
                make_preflight_check(
                    "reset_window",
                    PREFLIGHT_PASS,
                    "PASS",
                    language,
                    message=f"{config.reset_window_start}-{config.reset_window_end}",
                ),
                make_preflight_check(
                    "tokens",
                    PREFLIGHT_PASS
                    if self.command_builder.static_submit_token_policy_ready()
                    else PREFLIGHT_BLOCKED,
                    "PASS"
                    if self.command_builder.static_submit_token_policy_ready()
                    else "TOKENS_MISSING_OR_INVALID",
                    language,
                    message="Submit tokens: Configured"
                    if self.command_builder.static_submit_token_policy_ready()
                    else None,
                ),
                make_preflight_check(
                    "execute_ack",
                    PREFLIGHT_PASS
                    if self.live_control_panel.execute_ack_checkbox.isChecked()
                    else PREFLIGHT_BLOCKED,
                    "PASS"
                    if self.live_control_panel.execute_ack_checkbox.isChecked()
                    else "EXECUTE_ACK_NOT_CHECKED",
                    language,
                    message="OK"
                    if self.live_control_panel.execute_ack_checkbox.isChecked()
                    else None,
                ),
                make_preflight_check(
                    "submit_fast_ack",
                    PREFLIGHT_PASS
                    if (
                        not config.submit_fast_skip_confirm_button_ready
                        or self.live_control_panel.submit_fast_skip_ack_checkbox.isChecked()
                    )
                    else PREFLIGHT_BLOCKED,
                    "PASS"
                    if (
                        not config.submit_fast_skip_confirm_button_ready
                        or self.live_control_panel.submit_fast_skip_ack_checkbox.isChecked()
                    )
                    else "SUBMIT_FAST_ACK_NOT_CHECKED",
                    language,
                    message=(
                        "OK"
                        if (
                            not config.submit_fast_skip_confirm_button_ready
                            or self.live_control_panel.submit_fast_skip_ack_checkbox.isChecked()
                        )
                        else None
                    ),
                ),
            ]
            if self.process_runner.is_running:
                checks.append(
                    make_preflight_check(
                        "admin",
                        PREFLIGHT_BLOCKED,
                        "PROCESS_ALREADY_RUNNING",
                        language,
                    )
                )
            return ExecutePreflightResult(tuple(checks))

        def _start_smart_execute_normalize(self, config: LiveBuyUiConfig) -> bool:
            self._append_ui_event("SMART_EXECUTE_NORMALIZE_STARTED")
            self._set_runtime_stage("NORMALIZING", start=True)
            self._set_smart_execute_stage(
                "NORMALIZING",
                summary=translate("smart_execute.normalizing", config.language),
                normalize="running",
            )
            try:
                command = self.command_builder.normalize_window(config)
            except ValueError as exc:
                self._append_ui_event("SMART_EXECUTE_NORMALIZE_FAILED", reason=str(exc))
                self._show_live_error(str(exc))
                return False
            return self._start_non_armed_command(command, kind="smart_normalize")

        def _start_smart_execute_inspect(self, config: LiveBuyUiConfig) -> bool:
            self._append_ui_event("SMART_EXECUTE_INSPECT_STARTED")
            self._set_runtime_stage("INSPECTING_PROFILE")
            self._set_smart_execute_stage(
                "INSPECTING",
                summary=translate("smart_execute.inspecting", config.language),
                inspect="running",
            )
            self._set_diagnostics_state("running")
            try:
                command = self.command_builder.inspect_geometry(config)
            except ValueError as exc:
                self._append_ui_event("SMART_EXECUTE_INSPECT_FAILED", reason=str(exc))
                self._set_diagnostics_state("failure")
                self._show_live_error(str(exc))
                return False
            return self._start_non_armed_command(command, kind="smart_inspect")

        def _continue_smart_execute_after_inspect(self, config: LiveBuyUiConfig) -> bool:
            if not self.profile_state.is_validated:
                message = translate("smart_execute.profile_unvalidated", config.language)
                self._append_ui_event(
                    "SMART_EXECUTE_INSPECT_FAILED",
                    reason_code="PROFILE_NOT_VALIDATED",
                    profile_status=self.profile_state.status,
                )
                self._show_execute_blocked("PROFILE_NOT_VALIDATED", message)
                self._set_smart_execute_stage("FAILED", summary=message, execute="blocked")
                return False
            if self.profile_state.geometry_match_status == "Tolerance / Dung sai":
                warning = (
                    "Profile khớp bằng dung sai. Tọa độ vẫn dùng profile chuẩn."
                    if config.language == "vi"
                    else "Profile matched by tolerance. Coordinates remain canonical."
                )
                self._append_ui_event("SMART_EXECUTE_TOLERANCE_PROFILE_WARNING", message=warning)
                self.live_log_panel.append_stream(f"\n[UI] {warning}\n", "stderr")
            self._set_smart_execute_stage(
                "PREFLIGHT",
                summary=translate("smart_execute.preflight", config.language),
                normalize="complete",
                inspect="complete",
                setup="complete",
                execute="pending",
            )
            self._set_runtime_stage("PREFLIGHT")
            preflight = self._build_execute_preflight(config)
            self._log_execute_preflight(preflight)
            preflight_accepted = self._show_execute_preflight_dialog(preflight)
            if not preflight.can_continue:
                reason = preflight.primary_block_reason
                self._append_ui_event("SMART_EXECUTE_PREFLIGHT_BLOCKED", reason_code=reason)
                self._show_execute_blocked(reason, localized_reason(reason, config.language))
                self._set_smart_execute_stage("FAILED", summary=f"Execute blocked: {reason}", execute="blocked")
                self._set_runtime_stage("BLOCKED", detail=reason, terminal=True)
                return False
            if not preflight_accepted:
                self._append_ui_event("EXECUTE_PREFLIGHT_CANCELLED")
                self._append_ui_event("SMART_EXECUTE_PREFLIGHT_BLOCKED", reason_code="USER_CANCELLED")
                self._show_live_error("Execute BUY preflight was cancelled. No process was started.")
                self._set_smart_execute_stage(
                    "CANCELLED",
                    summary=translate("smart_execute.cancelled", config.language),
                    execute="cancelled",
                )
                self._set_runtime_stage("CANCELLED", detail="USER_CANCELLED", terminal=True)
                return False
            self._append_ui_event("EXECUTE_PREFLIGHT_PASSED")
            self._append_ui_event("SMART_EXECUTE_PREFLIGHT_PASSED")
            self._set_runtime_stage("WAITING_CONFIRMATION")
            if not self._last_monitor_passed:
                self.live_log_panel.append_stream(
                    "\n[UI] Warning: no successful Monitor-Test is recorded in this UI session.\n",
                    "stderr",
                )
            try:
                if not self._assert_admin_for_live("execute", config):
                    return False
                command = self.command_builder.execute_buy(config)
            except ValueError as exc:
                self._show_execute_blocked("COMMAND_BUILD_FAILED", str(exc))
                self._set_smart_execute_stage("FAILED", summary=str(exc), execute="blocked")
                self._set_runtime_stage("BLOCKED", detail="COMMAND_BUILD_FAILED", terminal=True)
                return False
            self._show_command_preview(command)
            if not self._confirm_execute_start(config, smart_setup_completed=True):
                self._append_ui_event("EXECUTE_CONFIRMATION_CANCELLED")
                self._append_ui_event("SMART_EXECUTE_CONFIRMATION_CANCELLED")
                self._show_live_error("Execute BUY confirmation was cancelled. No process was started.")
                self._set_smart_execute_stage(
                    "CANCELLED",
                    summary=translate("smart_execute.cancelled", config.language),
                    execute="cancelled",
                )
                self._set_runtime_stage("CANCELLED", detail="USER_CANCELLED", terminal=True)
                return False
            self._append_ui_event("EXECUTE_CONFIRMATION_ACCEPTED")
            self._append_ui_event("EXECUTE_ARMING_CONFIRMED_BY_UI")
            self.execute_armed_badge.setText("Execute armed: current run only")
            self._append_ui_event("SMART_EXECUTE_LIVE_PREPARATION_STARTED")
            self._set_runtime_stage("LIVE_PREPARATION")
            self._set_smart_execute_stage(
                "LIVE_PREPARATION",
                summary=translate("smart_execute.executing", config.language),
                execute="running",
            )
            if not self._prepare_live_run(command, kind="execute", arming_phrase=command.arming_phrase or ""):
                self._append_ui_event("SMART_EXECUTE_LIVE_PREPARATION_CANCELLED")
                self._set_smart_execute_stage(
                    "CANCELLED",
                    summary=translate("smart_execute.cancelled", config.language),
                    execute="cancelled",
                )
                self._set_runtime_stage("CANCELLED", detail="LIVE_PREPARATION_CANCELLED", terminal=True)
                return False
            self._append_ui_event("SMART_EXECUTE_LIVE_PREPARATION_COMPLETED")
            self._append_ui_event("SMART_EXECUTE_PROCESS_STARTED")
            self._set_runtime_stage("EXECUTING_BUY")
            self._set_smart_execute_stage(
                "EXECUTING",
                summary=translate("smart_execute.executing", config.language),
                execute="running",
            )
            return True

        def _request_armed_start(
            self,
            command: BuiltUiCommand,
            *,
            warning: str,

            kind: str,
        ) -> None:
            self._show_command_preview(command)
            title = "Live BUY safety confirmation"
            if kind == "monitor":
                self._append_ui_event("MONITOR_TEST_CONFIRMATION_DIALOG_SHOWN")
                answer = QMessageBox.question(self, title, warning)
                if answer != QMessageBox.StandardButton.Yes:
                    self._show_live_error("Monitor-test confirmation was cancelled. No process was started.")
                    return
                self._append_ui_event("MONITOR_TEST_ARMING_CONFIRMED_BY_UI")
            else:
                self._show_user_warning(title, warning)
            arming_phrase = command.arming_phrase or ""
            if not arming_phrase:
                self._show_live_error("No arming phrase is configured. No process was started.")
                return
            if kind == "execute":
                self.execute_armed_badge.setText("Execute armed: current run only")
            self._prepare_live_run(command, kind=kind, arming_phrase=arming_phrase)

        def _build_execute_preflight(self, config: LiveBuyUiConfig) -> ExecutePreflightResult:
            checks = []
            language = config.language
            checks.append(
                make_preflight_check(
                    "admin",
                    PREFLIGHT_PASS if self.admin_enabled else PREFLIGHT_BLOCKED,
                    "PASS" if self.admin_enabled else "ADMIN_REQUIRED_NOT_ELEVATED",
                    language,
                    message="OK" if self.admin_enabled else None,
                )
            )
            geometry_ok = self.profile_state.last_inspect_time != "never"
            checks.append(
                make_preflight_check(
                    "geometry",
                    PREFLIGHT_PASS if geometry_ok else PREFLIGHT_BLOCKED,
                    "PASS" if geometry_ok else "GEOMETRY_NOT_INSPECTED",
                    language,
                    message=self.profile_state.last_inspect_time if geometry_ok else None,
                )
            )
            status = self.profile_state.status.lower()
            if status in {"", "unknown"}:
                profile_result = PREFLIGHT_BLOCKED
                profile_reason = "PROFILE_STATUS_UNKNOWN"
            elif self.profile_state.is_validated:
                if self.profile_state.geometry_match_status == "Tolerance / Dung sai":
                    profile_result = PREFLIGHT_WARN
                    profile_reason = "PROFILE_MATCH_TOLERANCE"
                else:
                    profile_result = PREFLIGHT_PASS
                    profile_reason = "PASS"
            else:
                profile_result = PREFLIGHT_BLOCKED
                profile_reason = "PROFILE_NOT_VALIDATED"
            checks.append(
                make_preflight_check(
                    "profile",
                    profile_result,
                    profile_reason,
                    language,
                    message=(
                        self.profile_state.status
                        if profile_result == PREFLIGHT_PASS
                        else self.profile_state.profile_match_warning
                        if profile_result == PREFLIGHT_WARN
                        else None
                    ),
                )
            )
            row_ok = 1 <= config.favorite_row_index <= 14
            checks.append(
                make_preflight_check(
                    "favorite_row",
                    PREFLIGHT_PASS if row_ok else PREFLIGHT_BLOCKED,
                    "PASS" if row_ok else "FAVORITE_ROW_INVALID",
                    language,
                    message=f"favorite.player_row_{config.favorite_row_index:02d}" if row_ok else None,
                )
            )
            reset_ok = True
            try:
                config.validate_common()
            except ValueError:
                reset_ok = False
            checks.append(
                make_preflight_check(
                    "reset_window",
                    PREFLIGHT_PASS if reset_ok else PREFLIGHT_BLOCKED,
                    "PASS" if reset_ok else "RESET_WINDOW_INVALID",
                    language,
                    message=(
                        f"{config.reset_window_start}-{config.reset_window_end}"
                        if reset_ok
                        else None
                    ),
                )
            )

            tokens_ok = self.command_builder.static_submit_token_policy_ready()
            checks.append(
                make_preflight_check(
                    "tokens",
                    PREFLIGHT_PASS if tokens_ok else PREFLIGHT_BLOCKED,
                    "PASS" if tokens_ok else "TOKENS_MISSING_OR_INVALID",
                    language,
                    message="Submit tokens: Configured" if tokens_ok else None,
                )
            )
            execute_ack = self.live_control_panel.execute_ack_checkbox.isChecked()
            checks.append(
                make_preflight_check(
                    "execute_ack",
                    PREFLIGHT_PASS if execute_ack else PREFLIGHT_BLOCKED,
                    "PASS" if execute_ack else "EXECUTE_ACK_NOT_CHECKED",
                    language,
                    message="OK" if execute_ack else None,
                )
            )
            submit_fast_ack_required = config.submit_fast_skip_confirm_button_ready
            submit_fast_ack = self.live_control_panel.submit_fast_skip_ack_checkbox.isChecked()
            checks.append(
                make_preflight_check(
                    "submit_fast_ack",
                    PREFLIGHT_PASS
                    if (not submit_fast_ack_required or submit_fast_ack)
                    else PREFLIGHT_BLOCKED,
                    "PASS"
                    if (not submit_fast_ack_required or submit_fast_ack)
                    else "SUBMIT_FAST_ACK_NOT_CHECKED",
                    language,
                    message="OK" if submit_fast_ack or not submit_fast_ack_required else None,
                )
            )
            focus_enabled = config.focus_game_before_live_run
            checks.append(
                make_preflight_check(
                    "game_focus",
                    PREFLIGHT_PASS if focus_enabled else PREFLIGHT_WARN,
                    "PASS" if focus_enabled else "GAME_FOCUS_PREPARATION_DISABLED",
                    language,
                    message=(
                        "Focus preparation enabled"
                        if focus_enabled
                        else "Focus preparation disabled; CLI foreground handoff still applies."
                    ),
                )
            )
            if reset_ok and not is_inside_reset_window(
                config.reset_window_start, config.reset_window_end
            ):
                checks.append(
                    make_preflight_check(
                        "reset_window",
                        PREFLIGHT_WARN,
                        "CURRENT_TIME_OUTSIDE_RESET_WINDOW_WARNING",
                        language,
                    )
                )
            if self.process_runner.is_running:
                checks.append(
                    make_preflight_check(
                        "admin",
                        PREFLIGHT_BLOCKED,
                        "PROCESS_ALREADY_RUNNING",
                        language,
                    )
                )
            return ExecutePreflightResult(tuple(checks))

        def _log_execute_preflight(self, preflight: ExecutePreflightResult) -> None:
            for check in preflight.checks:
                self._append_ui_event("EXECUTE_PREFLIGHT_CHECK", **check.to_dict())

        def _show_execute_preflight_dialog(self, preflight: ExecutePreflightResult) -> bool:
            dialog = ExecutePreflightDialog(
                preflight,
                language=self.live_config.language,
                parent=self,
            )
            return int(dialog.exec()) == 1

        def _confirm_execute_start(
            self, config: LiveBuyUiConfig, *, smart_setup_completed: bool = False
        ) -> bool:
            self._append_ui_event("EXECUTE_CONFIRMATION_DIALOG_SHOWN")
            message = (
                (
                    "Normalize và Kiểm tra profile đã hoàn tất. Thao tác tiếp theo có thể đặt "
                    "một lệnh mua thật. Bạn có chắc muốn tiếp tục?"
                    if config.language == "vi"
                    else "Normalize and Inspect Profile completed. The next step can submit one "
                    "real BUY order. Continue?"
                )
                if smart_setup_completed
                else (
                    "Thao tac nay co the dat mot lenh mua that. Chi tiep tuc neu ban da kiem tra "
                    "dung dong cau thu, gio reset, profile va monitor-test."
                    if config.language == "vi"
                    else "This can submit one real BUY order. Continue only if you verified favorite row, "
                    "reset window, profile, and monitor-test."
                )
            )
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle(
                "Xac nhan chay mua that" if config.language == "vi" else "Confirm Execute BUY"
            )
            box.setText(message)
            run_text = (
                "Toi hieu, chay mua that"

                if config.language == "vi"
                else "I understand, Execute BUY"
            )
            run_button = box.addButton(run_text, QMessageBox.ButtonRole.AcceptRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.exec()
            return box.clickedButton() is run_button

        def _assert_admin_for_live(self, kind: str, config: LiveBuyUiConfig) -> bool:
            required = kind == "execute" or config.require_admin_for_live_runs
            if not required or self.admin_enabled:
                return True
            key = "admin.execute_blocked" if kind == "execute" else "admin.monitor_blocked"
            message = translate(key, config.language)
            self._show_live_error(message)
            self.live_log_panel.append_stream("\n[UI] ADMIN_REQUIRED_NOT_ELEVATED\n", "stderr")
            return False

        def _prepare_live_run(
            self,
            command: BuiltUiCommand,
            *,
            kind: str,
            arming_phrase: str,
        ) -> bool:
            config = self._collect_live_config()
            visibility_mode = self._choose_live_run_visibility(config)
            if visibility_mode is None:
                self._show_live_error("Live run visibility selection was cancelled.")
                return False
            should_minimize = visibility_mode == "minimize_before_run"
            if config.countdown_before_live_run and config.countdown_seconds > 0:
                if not self._run_live_countdown(config.countdown_seconds):
                    self._show_live_error("Live run countdown was cancelled.")
                    return False
            if should_minimize:
                self.showMinimized()
                self._restore_after_live_process = config.restore_ui_after_live_run
            if config.focus_game_before_live_run:
                result = self._game_focus_helper(config.title_contains)
                self.live_log_panel.append_stream(f"\n[UI] {result.message}\n")
                if not result.success:
                    if should_minimize:
                        self.showNormal()
                        self.raise_()
                    answer = QMessageBox.question(
                        self,
                        "FC Online focus warning",
                        f"{result.message}\nContinue and rely on the CLI foreground handoff?",
                    )
                    if answer != QMessageBox.StandardButton.Yes:
                        message = "Live run cancelled because FC Online could not be focused."
                        if kind == "execute":
                            self._show_execute_blocked("FOCUS_GAME_FAILED", message)
                        else:
                            self._show_live_error(message)
                        return False
                    if should_minimize:
                        self.showMinimized()
            return self._start_command(command, kind=kind, arming_phrase=arming_phrase)

        def _choose_live_run_visibility(self, config: LiveBuyUiConfig) -> str | None:
            mode = config.live_run_ui_visibility_mode
            if mode == "minimize_before_run":
                return "minimize_before_run"
            if mode == "keep_visible":
                return "keep_visible" if self._confirm_keep_visible_run(config) else None
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle(translate("visibility.ask_title", config.language))
            box.setText(translate("visibility.ask_message", config.language))
            remember_checkbox = QCheckBox(translate("visibility.remember", config.language))
            remember_checkbox.setChecked(config.remember_live_run_ui_visibility_choice)
            box.setCheckBox(remember_checkbox)
            minimize_button = box.addButton(
                translate("visibility.minimize_button", config.language),
                QMessageBox.ButtonRole.AcceptRole,
            )
            keep_button = box.addButton(
                translate("visibility.keep_button", config.language),
                QMessageBox.ButtonRole.ActionRole,
            )
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.exec()
            clicked = box.clickedButton()
            if clicked is minimize_button:
                if remember_checkbox.isChecked():
                    self._remember_live_visibility_choice("minimize_before_run")
                return "minimize_before_run"
            if clicked is keep_button:
                if not self._confirm_keep_visible_run(config):
                    return None
                if remember_checkbox.isChecked():
                    self._remember_live_visibility_choice("keep_visible")
                return "keep_visible"
            return None

        def _confirm_keep_visible_run(self, config: LiveBuyUiConfig) -> bool:
            answer = QMessageBox.question(
                self,

                translate("visibility.keep", config.language),
                translate("visibility.keep_warning", config.language),
            )
            return answer == QMessageBox.StandardButton.Yes

        def _remember_live_visibility_choice(self, mode: str) -> None:
            index = self.live_visibility_combo.findData(mode)
            if index >= 0:
                self.live_visibility_combo.setCurrentIndex(index)
            self.remember_visibility_checkbox.setChecked(True)
            self.live_config.live_run_ui_visibility_mode = mode
            self.live_config.remember_live_run_ui_visibility_choice = True
            try:
                self.settings_store.save(self._collect_live_config())
            except ValueError as exc:
                self._show_live_error(str(exc))

        def _run_live_countdown(self, seconds: int) -> bool:
            dialog = QProgressDialog("Preparing live run...", "Cancel", 0, seconds, self)
            dialog.setWindowTitle("Live BUY countdown")
            dialog.setAutoClose(False)
            dialog.setValue(0)
            loop = QEventLoop()
            timer = QTimer(self)
            elapsed = 0

            def tick() -> None:
                nonlocal elapsed
                elapsed += 1
                dialog.setLabelText(f"Starting in {max(0, seconds - elapsed)} seconds...")
                dialog.setValue(elapsed)
                if elapsed >= seconds:
                    loop.quit()

            timer.timeout.connect(tick)
            dialog.canceled.connect(loop.quit)
            timer.start(1000)
            loop.exec()
            timer.stop()
            cancelled = dialog.wasCanceled()
            dialog.close()
            return not cancelled and elapsed >= seconds

        def _on_focus_game(self) -> None:
            if not self.admin_enabled:
                self.live_log_panel.append_stream(
                    "\n[UI] Focus requested without Administrator privileges; Windows may reject it.\n",
                    "stderr",
                )
            result = self._game_focus_helper(self.live_config_panel.title_input.text())
            self.live_log_panel.append_stream(f"\n[UI] {result.message}\n")
            if not result.success:
                QMessageBox.warning(self, "Focus Game Window", result.message)

        def _on_restart_as_admin(self) -> None:
            try:
                self._save_live_settings()
            except Exception as exc:  # pragma: no cover - defensive UI boundary.
                self._show_live_error(str(exc))
                return
            script_path = self.project_root / "scripts/run_ui.py"
            args = ["--language", self.live_config.language]
            if self._admin_relauncher(script_path, build_safe_relaunch_args(args), self.project_root):
                self.close()
                return
            QMessageBox.warning(
                self,
                "Administrator",
                translate("admin.restart_failed", self.live_config.language),
            )

        def _on_language_changed(self, _index: int) -> None:
            self.apply_language(str(self.language_combo.currentData() or "vi"))

        def _on_theme_changed(self, _index: int) -> None:
            self.live_config.theme = normalize_theme_id(str(self.theme_combo.currentData() or "system"))
            self._apply_theme(self.live_config.theme)
            self._update_theme_preview()
            if hasattr(self, "settings_appearance_card"):
                self.settings_appearance_card.set_summary(self.theme_combo.currentText())

        def _on_visibility_mode_changed(self, _index: int) -> None:
            self.live_config.live_run_ui_visibility_mode = str(
                self.live_visibility_combo.currentData() or "ask_each_time"
            )
            self.minimize_ui_checkbox.setChecked(
                self.live_config.live_run_ui_visibility_mode == "minimize_before_run"
            )
            if hasattr(self, "live_visibility_section"):
                self.live_visibility_section.set_summary(self.live_visibility_combo.currentText())
            if hasattr(self, "settings_live_card"):
                self.settings_live_card.set_summary(self.live_visibility_combo.currentText())
            self.keep_visible_warning_label.setVisible(
                self.live_config.live_run_ui_visibility_mode == "keep_visible"
            )
            self._render_safety_chips()

        def _apply_theme(self, theme: str) -> None:
            normalized = normalize_theme_id(theme)
            self.setStyleSheet(build_app_stylesheet(normalized))
            if hasattr(self, "live_log_panel"):
                self.live_log_panel.set_appearance(normalized)

        def _update_theme_preview(self) -> None:
            if not hasattr(self, "theme_preview_card"):
                return
            selected = normalize_theme_id(str(self.theme_combo.currentData() or "system"))
            self.theme_preview_card.setStyleSheet(build_theme_preview_stylesheet(selected))
            self.theme_preview_title.setText(translate("theme.preview", self.live_config.language))
            self.theme_preview_caption.setText(
                translate("theme.preview_caption", self.live_config.language)
            )

        def apply_language(self, language: str) -> None:
            self.live_config.language = language if language in {"vi", "en"} else "en"
            language_index = self.language_combo.findData(self.live_config.language)
            if language_index >= 0 and self.language_combo.currentIndex() != language_index:
                self.language_combo.blockSignals(True)

                self.language_combo.setCurrentIndex(language_index)
                self.language_combo.blockSignals(False)
            tr = lambda key: translate(key, self.live_config.language)
            for index, key in enumerate(
                ("tab.run", "tab.diagnostics", "tab.calibration", "tab.logs", "tab.settings")
            ):
                self.tabs.setTabText(index, tr(key))
            for button, key in (
                (self.run_normalize_button, "button.normalize_compact"),
                (self.normalize_window_button, "button.normalize"),
                (self.run_inspect_button, "button.inspect_compact"),
                (self.inspect_geometry_button, "button.inspect"),
                (self.run_focus_game_button, "button.focus_game_compact"),
                (self.focus_game_button, "button.focus_game"),
                (self.benchmark_1920_button, "button.benchmark_1920"),
                (self.benchmark_1600_button, "button.benchmark_1600"),
                (self.run_copy_command_button, "button.copy_command"),
                (self.run_open_logs_button, "button.open_logs"),
                (self.run_open_diagnostics_button, "button.open_diagnostics"),
                (self.diagnostics_open_logs_button, "button.open_logs"),
                (self.open_diagnostics_button, "button.open_diagnostics"),
                (self.restart_admin_button, "button.restart_admin"),
                (self.run_restart_admin_button, "button.restart_admin"),
                (self.compact_side_panel_button, "button.compact_side_panel"),
                (self.change_hotkey_button, "button.change_hotkey"),
                (self.collapse_all_button, "button.collapse_all"),
                (self.expand_basic_button, "button.expand_basic"),
                (self.expand_all_button, "button.expand_all"),
                (self.run_show_full_command_button, "button.show_full_command"),
            ):
                button.setText(tr(key))
            for index, key in enumerate(("visibility.ask", "visibility.minimize", "visibility.keep")):
                self.live_visibility_combo.setItemText(index, tr(key))
            for index, theme_id in enumerate(theme_display_ids()):
                key = f"theme.{theme_id}"
                self.theme_combo.setItemText(index, tr(key))
            self._update_theme_preview()
            self.remember_visibility_checkbox.setText(tr("visibility.remember"))
            self.live_visibility_label.setText(tr("field.live_ui_compact"))
            self.minimize_ui_checkbox.setText(tr("live.minimize_checkbox"))
            self.restore_ui_checkbox.setText(tr("live.restore_checkbox"))
            self.focus_game_checkbox.setText(tr("live.focus_checkbox"))
            self.countdown_checkbox.setText(tr("live.countdown_checkbox"))
            self.require_admin_checkbox.setText(tr("live.require_admin_checkbox"))
            self.countdown_seconds_label.setText(tr("live.countdown_seconds"))
            self.keep_visible_warning_label.setText(tr("visibility.keep_warning"))
            self.settings_live_visibility_hint.setText(tr("settings.live_visibility_hint"))
            self.global_hotkey_checkbox.setText(tr("hotkey.enabled"))
            self.live_config_panel.retranslate_ui(tr)
            self.live_control_panel.retranslate_ui(tr)
            self.live_status_panel.retranslate_ui(tr)
            self.live_log_panel.retranslate_ui(self.live_config.language)
            self._retranslate_operational_tabs()
            if self.benchmark_result_value.text() in {
                "Not run", "Chưa chạy benchmark OCR.", "OCR benchmark has not run."
            }:
                self.benchmark_result_value.setText(
                    "Chưa chạy benchmark OCR."
                    if self.live_config.language == "vi"
                    else "OCR benchmark has not run."
                )
            self.run_view.retranslate(self.live_config.language)
            self.live_visibility_section.set_summary(self.live_visibility_combo.currentText())
            self.run_view.update_workflow_steps()
            self._update_runtime_indicator()
            self._apply_runtime_button_state()
            admin_text = tr("admin.enabled" if self.admin_enabled else "admin.disabled")
            self.admin_status_badge.setText(admin_text)
            self.settings_admin_status_badge.setText(admin_text)
            self.admin_banner.setText("" if self.admin_enabled else tr("admin.warning"))
            self.admin_banner.setVisible(not self.admin_enabled)
            self.run_restart_admin_button.setVisible(not self.admin_enabled)
            self.restart_admin_button.setVisible(not self.admin_enabled)
            self.live_control_panel.set_admin_status(
                self.admin_enabled or not self.live_config.require_admin_for_live_runs

            )
            if getattr(self, "_compact_tab_labels_active", False):
                self._apply_tab_labels_for_width(self.width())
            self._render_hotkey_state()
            self._render_safety_chips()

        def _retranslate_operational_tabs(self) -> None:
            vi = self.live_config.language == "vi"

            self.diagnostics_quick_card.set_title("Kiểm tra nhanh" if vi else "Quick Check")
            self.diagnostics_quick_card.set_summary("5 tác vụ" if vi else "5 actions")
            self.diagnostics_result_card.set_title(
                "Kết quả gần nhất" if vi else "Latest Result"
            )
            self.diagnostics_technical_card.set_title(
                "Chi tiết kỹ thuật" if vi else "Technical Details"
            )
            self.diagnostics_technical_card.set_summary(
                "Đường dẫn và mã" if vi else "Paths and IDs"
            )
            self.diagnostics_advanced_card.set_title(
                "Chẩn đoán nâng cao" if vi else "Advanced Diagnostics"
            )
            self.diagnostics_advanced_card.set_summary(
                "Chỉ diagnostic" if vi else "Diagnostic only"
            )
            self.allow_unvalidated_diagnostic_checkbox.setText(
                "Cho phép profile chưa xác thực chỉ cho monitor-test diagnostic"
                if vi
                else "Allow unvalidated profile for monitor-test diagnostics only"
            )
            self.diagnostics_advanced_notice.setText(
                "Chỉ dùng monitor-test diagnostic. Không cho phép Execute."
                if vi
                else "Monitor-Test diagnostics only. Execute is never permitted."
            )
            result_labels = (
                ("Profile", "Trạng thái", "Khớp", "Đo được", "Chuẩn", "OCR", "Lần kiểm tra cuối")
                if vi
                else ("Profile", "Status", "Match", "Measured", "Canonical", "OCR", "Last inspect")
            )
            for index, label in enumerate(result_labels):
                self.diagnostics_result_panel.set_label(index, label)
            self.diagnostics_match_summary_value.setText(
                ("Chưa kiểm tra" if vi else "Not checked")
                if self.profile_state.last_inspect_time == "never"
                else f"{'Dung sai' if vi else 'Tolerance'} {self.profile_state.measured_delta}"
                if self.profile_state.geometry_match_status == "Tolerance / Dung sai"
                else ("Chính xác" if vi else "Exact")
            )
            technical_labels = (
                ("Mã profile", "File profile", "Thư mục OCR", "Thời gian thô", "Sai lệch", "Dung sai", "Giải thích đầy đủ", "Mã lý do")
                if vi
                else ("Profile ID", "Fixed profile", "OCR template directory", "Raw timestamp", "Geometry delta", "Allowed tolerance", "Full match explanation", "Reason code")
            )
            for index, label in enumerate(technical_labels):
                self.diagnostics_technical_panel.set_label(index, label)

            self.calibration_panel.retranslate_ui(self.live_config.language)

            self.settings_appearance_card.set_title("Giao diện" if vi else "Appearance")
            self.settings_live_card.set_title("Chạy live" if vi else "Live Run")
            self.settings_safety_card.set_title("An toàn" if vi else "Safety")
            self.settings_advanced_card.set_title("Nâng cao" if vi else "Advanced")
            self.settings_appearance_card.set_summary(self.theme_combo.currentText())
            self.settings_advanced_card.set_summary("Đường dẫn" if vi else "Paths")
            self.settings_appearance_form.items[0].label.setText(
                "Ngôn ngữ" if vi else "Language"
            )
            self.settings_appearance_form.items[1].label.setText(
                "Giao diện" if vi else "Appearance"
            )
            self.settings_live_form.items[0].label.setText(
                "Hiển thị UI khi chạy live" if vi else "Live-run UI visibility"
            )
            self.settings_live_form.items[1].label.setText(
                "Số giây đếm ngược" if vi else "Countdown seconds"
            )
            for index, key in enumerate(("visibility.ask", "visibility.minimize", "visibility.keep")):
                self.settings_live_visibility_combo.setItemText(
                    index, translate(key, self.live_config.language)
                )
            self.settings_live_card.set_summary(self.settings_live_visibility_combo.currentText())
            self.settings_focus_game_checkbox.setText(
                "Đưa FC Online lên trước trước khi chạy" if vi else "Focus FC Online before live run"
            )
            self.settings_countdown_checkbox.setText(
                "Đếm ngược trước khi chạy live" if vi else "Show countdown before live run"
            )
            self.settings_restore_ui_checkbox.setText(
                "Mở lại UI sau khi chạy xong" if vi else "Restore UI after live run"
            )
            self.settings_live_visibility_hint.setText(
                "Các điều khiển này đồng bộ với thiết lập trong tab Chạy."
                if vi
                else "These controls mirror the authoritative settings on the Run tab."
            )
            self.settings_note.setText("Thông tin bảo mật" if vi else "Security information")
            self.settings_note.setToolTip(
                "Cụm từ arming và token submit không bao giờ được lưu."
                if vi
                else "Arming phrases and submit tokens are never saved."
            )
            self.save_settings_button.setText("Lưu cài đặt" if vi else "Save Settings")
            self.load_settings_button.setText("Tải lại cài đặt" if vi else "Reload Settings")
            safety_form = self.settings_safety_card.content.layout()
            for field, label in (
                (self.settings_admin_status_badge, "Quyền Administrator" if vi else "Administrator"),
                (self.hotkey_value_label, "Phím dừng khẩn cấp" if vi else "Emergency Stop hotkey"),
            ):
                label_widget = safety_form.labelForField(field)
                if label_widget is not None:
                    label_widget.setText(label)
            advanced_form = self.settings_advanced_card.content.layout()
            advanced_labels = (
                ("Profile registry", "Thư mục log", "Thư mục chẩn đoán")
                if vi
                else ("Profile registry", "Log directory", "Diagnostics directory")
            )
            for field, label in zip(
                (self.registry_path_input, self.log_directory_input, self.diagnostics_directory_input),
                advanced_labels,
            ):
                label_widget = advanced_form.labelForField(field)
                if label_widget is not None:
                    label_widget.setText(label)
            self._set_diagnostics_state(
                "empty" if self.profile_state.last_inspect_time == "never" else None
            )

        def _set_diagnostics_state(self, state: str | None) -> None:
            vi = self.live_config.language == "vi"
            if state is None:
                state = (
                    "unvalidated"
                    if not self.profile_state.is_validated
                    else "warning"
                    if self.profile_state.geometry_match_status == "Tolerance / Dung sai"
                    else "success"
                )
            messages = {
                "empty": (
                    "Chưa kiểm tra profile." if vi else "No profile inspection yet.",
                    "Hãy bấm Kiểm tra profile." if vi else "Run Inspect Profile to begin.",
                    "Not inspected",
                    "neutral",
                ),
                "running": (
                    "Đang kiểm tra profile…" if vi else "Inspecting profile…",
                    "Vui lòng chờ kết quả." if vi else "Please wait for the result.",
                    "Running",
                    "warning",
                ),
                "success": (
                    "Profile hợp lệ." if vi else "Profile is valid.",
                    "Có thể tiếp tục chạy thử." if vi else "You can continue to Monitor-Test.",
                    "PASS",
                    "success",
                ),
                "warning": (
                    (
                        f"Khớp bằng dung sai {self.profile_state.measured_delta}."
                        if vi
                        else f"Matched by tolerance {self.profile_state.measured_delta}."
                    ),
                    "Kiểm tra vị trí UI game trước khi chạy." if vi else "Verify game placement before running.",
                    "WARN",
                    "warning",
                ),
                "unvalidated": (
                    "Profile chưa được xác thực." if vi else "Profile is not validated.",
                    (
                        "Chỉ dùng monitor-test diagnostic khi đã bật cho phép nâng cao."
                        if vi
                        else "Use only for diagnostic Monitor-Test with the advanced allowance."
                    ),
                    "WARN",
                    "warning",
                ),
                "failure": (
                    "Không tìm thấy profile phù hợp." if vi else "No matching profile found.",
                    "Chuẩn hóa cửa sổ rồi kiểm tra lại." if vi else "Normalize the window, then inspect again.",
                    "BLOCKED",
                    "danger",
                ),
            }
            message, recommendation, summary, tone = messages[state]
            self.diagnostics_state_label.setText(message)
            self.diagnostics_recommendation_label.setText(recommendation)
            self.diagnostics_raw_reason_value.setText(
                {
                    "empty": "PROFILE_NOT_INSPECTED",
                    "running": "PROFILE_INSPECT_RUNNING",
                    "success": "PROFILE_MATCHED",
                    "warning": "PROFILE_MATCH_TOLERANCE",
                    "unvalidated": "PROFILE_UNVALIDATED",
                    "failure": "PROFILE_NO_MATCH",
                }[state]
            )
            self.diagnostics_result_card.set_summary(summary, tone=tone)

        def _start_non_armed_command(self, command: BuiltUiCommand, *, kind: str) -> bool:
            self._show_command_preview(command)
            return self._start_command(command, kind=kind, arming_phrase=None)

        def _on_normalize_window(self) -> None:
            if not self.admin_enabled:
                self.live_log_panel.append_stream(
                    "\n[UI] Warning: Normalize Window is running without Administrator privileges.\n",
                    "stderr",
                )
            try:
                command = self.command_builder.normalize_window(self._collect_live_config())
            except ValueError as exc:
                self._show_live_error(str(exc))
                return
            self._start_non_armed_command(command, kind="normalize")

        def _on_inspect_geometry(self) -> None:
            self._set_diagnostics_state("running")
            if not self.admin_enabled:
                self.live_log_panel.append_stream(
                    "\n[UI] Warning: Inspect Geometry is running without Administrator privileges.\n",
                    "stderr",
                )
            try:
                command = self.command_builder.inspect_geometry(self._collect_live_config())
            except ValueError as exc:
                self._set_diagnostics_state("failure")
                self._show_live_error(str(exc))
                return
            self._start_non_armed_command(command, kind="inspect")

        def _start_command(
            self,
            command: BuiltUiCommand,
            *,
            kind: str,
            arming_phrase: str | None,
        ) -> bool:
            self.current_live_command = command
            self.current_process_kind = kind
            if kind in {"inspect", "smart_inspect"}:
                self._inspect_output_chunks = []
            try:
                self.process_runner.start(
                    command.as_list(),
                    arming_phrase=arming_phrase,
                    admin_required=(
                        kind == "execute"
                        or (kind == "monitor" and self.live_config.require_admin_for_live_runs)
                    ),
                    admin_elevated=self.admin_enabled,
                )
            except (RuntimeError, ValueError) as exc:
                self.current_live_command = None
                self.current_process_kind = ""
                self._show_live_error(str(exc))
                if kind in {"monitor", "execute", "smart_normalize", "smart_inspect"}:
                    self._set_runtime_stage("FAILED", detail=str(exc), terminal=True)
                if self._restore_after_live_process:
                    self.showNormal()
                    self.raise_()
                    self.activateWindow()
                    self._restore_after_live_process = False
                return False
            if kind == "execute":
                self._append_ui_event("EXECUTE_PROCESS_STARTED")
                self._set_runtime_stage("EXECUTING_BUY")
            elif kind == "monitor":
                self._append_ui_event("MONITOR_TEST_PROCESS_STARTED")
                self._set_runtime_stage("MONITOR_TEST", start=True)
            self.live_log_panel.set_run_paths(command.run_paths)
            self.tabs.setCurrentWidget(
                self.run_tab
                if kind in {"monitor", "execute", "smart_normalize", "smart_inspect"}
                else self.logs_tab
            )
            return True

        def _show_command_preview(self, command: BuiltUiCommand) -> None:
            preview = preview_command(command.as_list(), project_root=self.project_root)
            self.run_command_preview.setPlainText(preview)
            if "NON-SUBMIT" in command.safety_label:
                safety_text = translate("monitor.safety", self.live_config.language)
            elif "SINGLE BUY" in command.safety_label:
                safety_text = translate("execute.safety", self.live_config.language)
            else:
                safety_text = command.safety_label
            self.run_safety_label.setText(safety_text)
            paths = command.run_paths
            summary = (
                f"{command.description} | {safety_text} | admin="
                f"{'enabled' if self.admin_enabled else 'required'} | profile=auto | "
                f"row={self.live_config_panel.favorite_row_input.value()} | reset="
                f"{self.live_config_panel.reset_start_time.time().toString('HH:mm:ss')}-"
                f"{self.live_config_panel.reset_end_time.time().toString('HH:mm:ss')} | "
                f"event_log={paths.event_log if paths else '-'} | "
                f"price_log={paths.price_read_log if paths else '-'}"
            )
            self.command_summary_label.setText(summary)
            self.command_summary_label.setToolTip(summary)
            self.live_log_panel.set_command(preview)
            self.live_log_panel.set_run_paths(command.run_paths)
            if command.run_paths is not None:
                self.run_event_log_path.setText(command.run_paths.event_log.name)
                self.run_event_log_path.setToolTip(str(command.run_paths.event_log))
                self.run_price_log_path.setText(command.run_paths.price_read_log.name)
                self.run_price_log_path.setToolTip(str(command.run_paths.price_read_log))
                output_json = command.run_paths.output_json
                self.run_result_json_path.setText(output_json.name if output_json else "-")
                self.run_result_json_path.setToolTip(str(output_json) if output_json else "")
            self.command_preview_section.set_summary(command.description)
            self.run_view.update_logs_summary()

        def _run_benchmark(self, geometry: str) -> None:
            command = self.command_builder.benchmark_ocr(geometry)
            self._start_non_armed_command(command, kind=f"benchmark:{geometry}")

        def _run_capture(self, page: str) -> None:

            try:
                config = self._collect_live_config()
                command = self.command_builder.capture_regions(
                    config,
                    fixed_profile_path=self.profile_state.fixed_profile_path,
                    page=page,
                )
            except ValueError as exc:
                self._show_live_error(str(exc))
                return
            output_index = command.arguments.index("--output-dir") + 1
            self.latest_capture_dir = self.project_root / command.arguments[output_index]
            self._start_non_armed_command(command, kind=f"capture:{page}")

        def _on_stop_live(self) -> None:
            if self._smart_execute_active:
                self._smart_execute_stop_requested = True
                self._append_ui_event("SMART_EXECUTE_STOPPED_BY_USER")
            if self.process_runner.is_running or self._smart_execute_active:
                self._set_runtime_stage("STOPPING")
            self.live_status_panel.safety_state_value.setText("STOP_REQUESTED")
            self.live_log_panel.append_stream(
                "\n[UI] Stop requested. An already-clicked game action cannot be recalled.\n",
                "stderr",
            )
            self.process_runner.stop()
            if self._smart_execute_active and not self.process_runner.is_running:
                self._finish_smart_execute("STOPPED", keep_steps=True)

        def _on_emergency_stop_live(self) -> None:
            self._request_emergency_stop(source="button")

        def _on_live_running_changed(self, running: bool) -> None:
            self.live_control_panel.set_live_running(running)
            self.live_config_panel.set_live_editing_enabled(not running)
            for button in (
                self.normalize_window_button,
                self.inspect_geometry_button,
                self.focus_game_button,
                self.run_normalize_button,
                self.run_inspect_button,
                self.run_focus_game_button,
                self.benchmark_1920_button,
                self.benchmark_1600_button,
                self.calibration_panel.capture_favorite_button,
                self.calibration_panel.capture_buy_button,
            ):
                button.setEnabled(not running)
            if running:
                self.live_status_panel.set_process_running()
            if self._smart_execute_active:
                self._set_smart_execute_controls_enabled(False)
            self.live_log_panel.set_running(running)
            self._apply_runtime_button_state()
            self._render_safety_chips()

        def _on_process_stdout(self, text: str) -> None:
            if self.current_process_kind in {"inspect", "smart_inspect"}:
                self._inspect_output_chunks.append(text)
            self.live_log_panel.append_stream(text, "stdout")

        def _on_process_stderr(self, text: str) -> None:
            if self.current_process_kind in {"inspect", "smart_inspect"}:
                self._inspect_output_chunks.append(text)
            self.live_log_panel.append_stream(text, "stderr")

        def _on_live_event(self, event: ParsedLiveBuyEvent) -> None:
            self.live_log_panel.append_event(event)
            self.live_status_panel.apply_event(event)
            if event.event_name == "GEOMETRY_INSPECT_CLIENT_SIZE":
                physical = event.metadata.get("physical")
                if physical:
                    self.profile_state.physical_client = str(physical)
            if event.event_name == "PROFILE_AUTO_MATCH_EXACT":
                self.profile_state.geometry_match_status = "exact match"
                measured = event.metadata.get("measured")
                canonical = event.metadata.get("canonical")
                if measured:
                    self.profile_state.physical_client = str(measured)
                if canonical:
                    self.profile_state.canonical_physical_client = str(canonical)
                self.profile_state.measured_delta = "0 x 0 px"
                tolerance = event.metadata.get("tolerance_px")
                if tolerance is not None:
                    self.profile_state.profile_match_tolerance_px = f"{tolerance} px"
                self.profile_state.profile_match_warning = ""
                self.profile_state.last_inspect_time = datetime.now().astimezone().isoformat()
            if event.event_name == "PROFILE_AUTO_MATCH_TOLERANCE":
                self.profile_state.geometry_match_status = "Tolerance / Dung sai"
                measured = event.metadata.get("measured")
                canonical = event.metadata.get("canonical")
                delta_width = event.metadata.get("delta_width")
                delta_height = event.metadata.get("delta_height")
                tolerance = event.metadata.get("tolerance_px")
                warning = event.metadata.get("profile_match_warning") or (
                    "Selected canonical profile by size tolerance. Coordinates remain canonical; "
                    "no runtime scaling is applied."
                )
                if measured:
                    self.profile_state.physical_client = str(measured)
                if canonical:
                    self.profile_state.canonical_physical_client = str(canonical)
                if delta_width is not None and delta_height is not None:
                    self.profile_state.measured_delta = f"{int(delta_width):+d} x {int(delta_height):+d} px"
                if tolerance is not None:
                    self.profile_state.profile_match_tolerance_px = f"{tolerance} px"
                self.profile_state.profile_match_warning = str(warning)
                self.profile_state.last_inspect_time = datetime.now().astimezone().isoformat()
            if event.event_name in {
                "GEOMETRY_PROFILE_MATCH_FOUND",

                "PROFILE_AUTO_DETECTED",
                "PROFILE_GEOMETRY_APPROVED",
            }:
                profile_id = event.metadata.get("profile_id")
                status = event.metadata.get("status")
                fixed_profile = event.metadata.get("fixed_profile")
                if profile_id:
                    self.profile_state.profile_id = str(profile_id)
                if status:
                    self.profile_state.status = str(status)
                if fixed_profile:
                    self.profile_state.fixed_profile_path = str(fixed_profile)
                if self.profile_state.geometry_match_status not in {"Tolerance / Dung sai"}:
                    self.profile_state.geometry_match_status = "exact match"
                self.profile_state.last_inspect_time = datetime.now().astimezone().isoformat()
                self._enrich_profile_from_registry()
            if event.event_name == "PROFILE_AUTO_STATUS" and event.metadata.get("status"):
                self.profile_state.status = str(event.metadata["status"])
            if event.event_name == "DIGIT_TEMPLATE_CONFIDENCE_THRESHOLD_SELECTED":
                threshold = event.metadata.get("threshold")
                if threshold is not None:
                    self.profile_state.ocr_threshold = str(threshold)
            self._render_profile_state()

        def _update_profile_state_from_inspect_payload(self, payload: dict[str, Any]) -> bool:
            if not inspect_payload_is_matched(payload):
                return False
            selected = payload.get("selected_profile")
            if not isinstance(selected, dict):
                return False
            profile_id = selected.get("profile_id")
            status = selected.get("status")
            if not profile_id or not status:
                return False
            measured_width = payload.get("measured_physical_client_width") or payload.get("physical_client_width")
            measured_height = payload.get("measured_physical_client_height") or payload.get("physical_client_height")
            canonical_width = payload.get("canonical_physical_client_width") or selected.get("physical_client_width")
            canonical_height = payload.get("canonical_physical_client_height") or selected.get("physical_client_height")
            delta_width = payload.get("measured_delta_width")
            delta_height = payload.get("measured_delta_height")
            match_mode = str(payload.get("profile_match_mode") or "exact").lower()
            tolerance = payload.get("profile_match_tolerance_px")
            warning = str(
                payload.get("profile_match_warning")
                or (
                    "Selected canonical profile by size tolerance. Coordinates remain canonical; "
                    "no runtime scaling is applied."
                )
                if match_mode == "tolerance"
                else ""
            )

            self.profile_state.profile_id = str(profile_id)
            self.profile_state.status = str(status)
            fixed_profile = selected.get("fixed_profile")
            if fixed_profile:
                self.profile_state.fixed_profile_path = str(fixed_profile)
            digit_template_dir = selected.get("digit_template_dir")
            if digit_template_dir:
                self.profile_state.digit_template_dir = str(digit_template_dir)
            if measured_width is not None and measured_height is not None:
                self.profile_state.physical_client = f"{measured_width}x{measured_height}"
            if canonical_width is not None and canonical_height is not None:
                self.profile_state.canonical_physical_client = f"{canonical_width}x{canonical_height}"
            if delta_width is not None and delta_height is not None:
                self.profile_state.measured_delta = f"{int(delta_width):+d} x {int(delta_height):+d} px"
            elif match_mode == "exact":
                self.profile_state.measured_delta = "0 x 0 px"
            if tolerance is not None:
                self.profile_state.profile_match_tolerance_px = f"{tolerance} px"
            self.profile_state.profile_match_warning = warning
            self.profile_state.geometry_match_status = "Tolerance / Dung sai" if match_mode == "tolerance" else "exact match"
            self.profile_state.last_inspect_time = datetime.now().astimezone().isoformat()
            confidence = selected.get("digit_template_min_confidence")
            if isinstance(confidence, dict) and confidence.get("buy.max_price") is not None:
                self.profile_state.ocr_threshold = str(confidence["buy.max_price"])
            self._enrich_profile_from_registry()
            self._render_profile_state()
            return True

        def _profile_state_has_matched_inspection(self) -> bool:
            return (
                self.profile_state.last_inspect_time != "never"
                and self.profile_state.profile_id not in {"", "unknown"}
                and self.profile_state.status not in {"", "unknown"}
                and self.profile_state.geometry_match_status in {"exact match", "Tolerance / Dung sai"}
            )

        def _record_geometry_state_updated(self) -> None:
            self.geometry_inspected_badge.setText("Geometry inspected: pass")
            self.live_status_panel.last_error_value.setText("-")
            self._append_ui_event(
                "UI_GEOMETRY_STATE_UPDATED",
                profile_id=self.profile_state.profile_id,
                status=self.profile_state.status,
                profile_match_mode=self.profile_state.geometry_match_status,
                measured_size=self.profile_state.physical_client,
                canonical_size=self.profile_state.canonical_physical_client,
                delta=self.profile_state.measured_delta,
                tolerance=self.profile_state.profile_match_tolerance_px,

            )

        def _set_smart_execute_stage(
            self,
            stage: str,
            *,
            summary: str = "",
            normalize: str | None = None,
            inspect: str | None = None,
            setup: str | None = None,
            monitor: str | None = None,
            execute: str | None = None,
        ) -> None:
            self._smart_execute_stage = stage
            if summary:
                self._smart_execute_summary = summary
            updates = {
                "normalize": normalize,
                "inspect": inspect,
                "setup": setup,
                "monitor": monitor,
                "execute": execute,
            }
            for key, value in updates.items():
                if value is not None:
                    self._smart_execute_step_states[key] = value
            if hasattr(self, "run_view"):
                self.run_view.update_workflow_steps()

        def _finish_smart_execute(self, outcome: str, *, keep_steps: bool = False) -> None:
            if outcome == "FINISHED":
                self._append_ui_event("SMART_EXECUTE_FINISHED")
                self._set_runtime_stage("FINISHED", terminal=True)
            elif outcome == "STOPPED":
                self._append_ui_event("SMART_EXECUTE_STOPPED_BY_USER")
                self._set_smart_execute_stage(
                    "STOPPED",
                    summary=translate("smart_execute.stopped", self.live_config.language),
                    execute="stopped",
                )
                self._set_runtime_stage("STOPPING", detail="USER_STOPPED", terminal=True)
            elif outcome == "FAILED" and self._runtime_stage not in {"BLOCKED", "CANCELLED", "FAILED"}:
                self._set_runtime_stage("FAILED", terminal=True)
            self._smart_execute_active = False
            self._smart_execute_stop_requested = False
            self._smart_execute_stage = outcome
            if not keep_steps and outcome == "FINISHED":
                self._smart_execute_step_states = {}
                self._smart_execute_summary = ""
            self._set_smart_execute_controls_enabled(True)
            if hasattr(self, "run_view"):
                self.run_view.refresh_summaries()

        def _set_smart_execute_controls_enabled(self, enabled: bool) -> None:
            if enabled:
                self.live_control_panel.set_live_running(False)
                self.live_config_panel.set_live_editing_enabled(True)
            for button in (
                self.normalize_window_button,
                self.inspect_geometry_button,
                self.focus_game_button,
                self.run_normalize_button,
                self.run_inspect_button,
                self.run_focus_game_button,
            ):
                button.setEnabled(enabled and not self.process_runner.is_running)
            if not enabled:
                self.live_control_panel.monitor_button.setEnabled(False)
                self.live_control_panel.execute_button.setEnabled(False)
                self.live_control_panel.stop_live_button.setEnabled(self.process_runner.is_running)
                self.live_control_panel.emergency_stop_live_button.setEnabled(True)
            self._apply_runtime_button_state()

        def _handle_smart_execute_process_finished(self, kind: str, exit_code: int) -> None:
            if self._smart_execute_stop_requested:
                self._finish_smart_execute("STOPPED", keep_steps=True)
                self.current_process_kind = ""
                return
            try:
                config = self._collect_live_config()
            except ValueError as exc:
                self._append_ui_event("SMART_EXECUTE_EARLY_BLOCKED", reason=str(exc))
                self._show_live_error(str(exc))
                self._finish_smart_execute("FAILED", keep_steps=True)
                self.current_process_kind = ""
                return
            config.allow_submit_buy = True
            config.confirm_submit_token = ""
            config.trusted_max_price_click_token = ""
            if kind == "smart_normalize":
                self.window_normalized_badge.setText(
                    f"Window normalized: {'pass' if exit_code == 0 else 'fail'}"
                )
                if exit_code != 0:
                    message = (
                        "Không thể chuẩn hóa cửa sổ game. Hãy kiểm tra FC Online đang mở rồi thử lại."
                        if config.language == "vi"
                        else "Could not normalize the game window. Make sure FC Online is open and try again."
                    )
                    self._append_ui_event("SMART_EXECUTE_NORMALIZE_FAILED", exit_code=exit_code)
                    self._show_live_error(message)
                    self._set_smart_execute_stage("FAILED", summary=message, normalize="failed", execute="blocked")
                    self._finish_smart_execute("FAILED", keep_steps=True)
                    self.current_process_kind = ""
                    return
                self._append_ui_event("SMART_EXECUTE_NORMALIZE_SUCCEEDED")
                self._set_smart_execute_stage("INSPECTING", normalize="complete")
                if not self._start_smart_execute_inspect(config):
                    self._finish_smart_execute("FAILED", keep_steps=True)
                return
            if kind == "smart_inspect":
                inspected = self._finalize_inspect_geometry_state(exit_code)
                if not inspected:
                    message = translate("smart_execute.inspect_failed", config.language)
                    self._append_ui_event("SMART_EXECUTE_INSPECT_FAILED", exit_code=exit_code)
                    self._show_live_error(message)
                    self._set_smart_execute_stage("FAILED", summary=message, inspect="failed", execute="blocked")
                    self._finish_smart_execute("FAILED", keep_steps=True)
                    self.current_process_kind = ""
                    return
                self._append_ui_event("SMART_EXECUTE_INSPECT_SUCCEEDED")
                self._set_smart_execute_stage("PREFLIGHT", inspect="complete", setup="complete")
                if not self._continue_smart_execute_after_inspect(config):
                    self._finish_smart_execute("FAILED", keep_steps=True)
                    self.current_process_kind = ""

        def _finalize_inspect_geometry_state(self, exit_code: int) -> bool:
            text = "".join(self._inspect_output_chunks)
            payload = extract_last_json_object(text)
            if exit_code == 0 and self._update_profile_state_from_inspect_payload(payload or {}):
                self._record_geometry_state_updated()
                self._set_diagnostics_state(
                    "unvalidated"
                    if not self.profile_state.is_validated
                    else "warning"
                    if self.profile_state.geometry_match_status == "Tolerance / Dung sai"
                    else "success"
                )
                return True
            if exit_code == 0 and payload is None and self._profile_state_has_matched_inspection():
                self._record_geometry_state_updated()
                self._set_diagnostics_state("success")
                return True
            self.profile_state = UiProfileState()
            self._render_profile_state()
            self.geometry_inspected_badge.setText("Geometry inspected: fail")
            self._set_diagnostics_state("failure")
            self._append_ui_event(
                "UI_GEOMETRY_STATE_NOT_UPDATED",
                exit_code=exit_code,
                parsed_status=payload.get("status") if isinstance(payload, dict) else None,
                reason="inspect process did not exit cleanly with a matched profile JSON result",
            )
            return False

        def _on_live_process_finished(self, exit_code: int) -> None:
            kind = self.current_process_kind
            self.live_log_panel.append_stream(f"\n[UI] Process exited with code {exit_code}.\n")
            self.live_log_panel.finish_run(exit_code)
            if kind in {"smart_normalize", "smart_inspect"}:
                if not self._smart_execute_active and not self._smart_execute_stop_requested:
                    self.current_process_kind = ""
                    self._render_safety_chips()
                    return
                self._handle_smart_execute_process_finished(kind, exit_code)
                return
            if kind.startswith("benchmark:"):
                self._render_benchmark_result(kind.split(":", 1)[1])
                self.ocr_benchmark_badge.setText(
                    f"OCR benchmark: {'pass' if exit_code == 0 else 'fail'}"
                )
            elif kind == "normalize":
                self.window_normalized_badge.setText(
                    f"Window normalized: {'pass' if exit_code == 0 else 'fail'}"
                )
            elif kind == "inspect":
                self._finalize_inspect_geometry_state(exit_code)
            elif kind == "monitor":
                self._last_monitor_passed = exit_code == 0
                self.monitor_result_badge.setText(
                    f"Monitor-test last result: {'pass' if exit_code == 0 else 'fail'}"
                )
            if exit_code != 0 and self.live_status_panel.last_error_value.text() == "-":
                self.live_status_panel.last_error_value.setText(f"Process exited with code {exit_code}")
            self.live_control_panel.clear_ephemeral_secrets()
            self.execute_armed_badge.setText("Execute armed: no")
            if self._restore_after_live_process:
                self.showNormal()
                self.raise_()
                self.activateWindow()
                self._restore_after_live_process = False
            self.current_process_kind = ""
            if kind == "execute" and self._smart_execute_active:
                self._finish_smart_execute("FINISHED")
            elif kind in {"monitor", "execute"}:
                self._set_runtime_stage(
                    "FINISHED" if exit_code == 0 else "FAILED",
                    detail=f"exit_code={exit_code}",
                    terminal=True,
                )
            elif self._runtime_stage in {"STOPPING", "MONITOR_TEST", "EXECUTING_BUY"}:
                self._set_runtime_stage(
                    "FINISHED" if exit_code == 0 else "FAILED",
                    detail=f"exit_code={exit_code}",
                    terminal=True,
                )
            self._render_safety_chips()

        def _on_live_process_error(self, message: str) -> None:
            self.live_log_panel.append_stream(f"\n[UI] {message}\n", "stderr")
            self.live_log_panel.set_error(message)
            self.live_status_panel.last_error_value.setText(message)
            self._set_runtime_stage("FAILED", detail=message, terminal=True)
            if self._restore_after_live_process and not self.process_runner.is_running:
                self.showNormal()
                self.raise_()
                self.activateWindow()
                self._restore_after_live_process = False
            self._render_safety_chips()

        def _on_live_emergency_stopped(self) -> None:
            self.live_status_panel.set_emergency_stopped()
            self.live_log_panel.append_stream("\n[UI] EMERGENCY STOPPED.\n", "stderr")
            self.live_log_panel.set_error("EMERGENCY_STOPPED", aborted=True)
            self._set_runtime_stage("CANCELLED", detail="EMERGENCY_STOPPED", terminal=True)
            self._render_safety_chips()

        def _request_emergency_stop(self, *, source: str) -> None:
            self._append_ui_event("EMERGENCY_STOP_REQUESTED", source=source)
            if not self.process_runner.is_running:
                self._append_ui_event("EMERGENCY_STOP_NO_PROCESS_RUNNING", source=source)
                self.live_status_panel.set_emergency_stopped()
                self.live_log_panel.append_stream(
                    f"\n[UI] {translate('hotkey.triggered', self.live_config.language)}\n",
                    "stderr",
                )
                self._set_runtime_stage("CANCELLED", detail="EMERGENCY_STOP_NO_PROCESS_RUNNING", terminal=True)
                return
            self.process_runner.emergency_stop()
            self._append_ui_event("EMERGENCY_STOP_PROCESS_KILLED", source=source)
            self._set_runtime_stage("STOPPING", detail="EMERGENCY_STOP")

        def _on_emergency_hotkey_triggered(self, hotkey: str) -> None:
            self._append_ui_event("EMERGENCY_HOTKEY_TRIGGERED", hotkey=hotkey)
            self._request_emergency_stop(source="hotkey")

        def _on_emergency_hotkey_registered(self, hotkey: str) -> None:
            self._append_ui_event("EMERGENCY_HOTKEY_REGISTERED", hotkey=hotkey)
            self._show_hotkey_registration_warning = False
            self._render_hotkey_state()

        def _on_emergency_hotkey_registration_failed(self, hotkey: str, reason: str) -> None:
            self._append_ui_event(
                "EMERGENCY_HOTKEY_REGISTRATION_FAILED",
                hotkey=hotkey,
                reason=reason,
            )
            self.live_log_panel.append_stream(
                f"\n[UI] Emergency hotkey global registration failed: {reason}\n",
                "stderr",
            )
            if self._show_hotkey_registration_warning:
                QMessageBox.warning(self, "Emergency Stop hotkey", reason)
                self._show_hotkey_registration_warning = False
            self._render_hotkey_state()


        def _enrich_profile_from_registry(self) -> None:
            try:
                registry_path = self.project_root / self.registry_path_input.text().strip()
                payload = json.loads(registry_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return
            for entry in payload.get("profiles", []):
                if entry.get("profile_id") != self.profile_state.profile_id:
                    continue
                self.profile_state.status = str(entry.get("status", self.profile_state.status))
                self.profile_state.fixed_profile_path = str(
                    entry.get("fixed_profile", self.profile_state.fixed_profile_path)
                )
                self.profile_state.digit_template_dir = str(entry.get("digit_template_dir", ""))
                width = entry.get("physical_client_width")
                height = entry.get("physical_client_height")
                if width and height:
                    canonical = f"{width}x{height}"
                    self.profile_state.canonical_physical_client = canonical
                    if self.profile_state.geometry_match_status != "Tolerance / Dung sai":
                        self.profile_state.physical_client = canonical
                        self.profile_state.measured_delta = "0 x 0 px"
                tolerance = entry.get("size_tolerance_px", payload.get("profile_size_tolerance_px"))
                if tolerance is not None:
                    self.profile_state.profile_match_tolerance_px = f"{tolerance} px"
                threshold = entry.get("digit_template_min_confidence", {}).get("buy.max_price")
                self.profile_state.ocr_threshold = str(threshold) if threshold is not None else "default"
                break

        def _render_profile_state(self) -> None:
            profile = self.profile_state
            values = self.profile_display_values
            vi = self.live_config.language == "vi"
            not_checked = "Chưa kiểm tra profile" if vi else "Profile not inspected"
            not_measured = "Chưa đo" if vi else "Not measured"
            values["physical_client"].setText(
                not_measured if profile.physical_client == "unknown" else profile.physical_client
            )
            values["canonical_client"].setText(
                not_checked
                if profile.canonical_physical_client == "unknown"
                else profile.canonical_physical_client
            )
            values["measured_delta"].setText(profile.measured_delta)
            values["tolerance"].setText(profile.profile_match_tolerance_px)
            values["profile_id"].setText(profile.profile_id)
            values["fixed_profile"].setText(profile.fixed_profile_path or "-")
            values["digit_template_dir"].setText(profile.digit_template_dir or "-")
            values["status"].setText(not_checked if profile.status == "unknown" else profile.status)
            values["threshold"].setText(profile.ocr_threshold)
            values["last_inspect"].setText(profile.last_inspect_time)
            match_text = profile.geometry_match_status
            if profile.profile_match_warning:
                match_text = f"{match_text} - {profile.profile_match_warning}"
            values["match"].setText(match_text)
            self.diagnostics_match_summary_value.setText(
                ("Chưa kiểm tra" if vi else "Not checked")
                if profile.last_inspect_time == "never"
                else f"{'Dung sai' if vi else 'Tolerance'} {profile.measured_delta}"
                if profile.geometry_match_status == "Tolerance / Dung sai"
                else ("Chính xác" if vi else "Exact")
            )
            for key in ("profile_id", "fixed_profile", "digit_template_dir", "match"):
                values[key].setToolTip(values[key].text())
            status_tone = "success" if profile.is_validated else "warning"
            self.diagnostics_result_card.set_summary(
                profile.status if profile.status != "unknown" else "Not inspected",
                tone=status_tone if profile.status != "unknown" else "neutral",
            )
            if profile.last_inspect_time != "never":
                self._set_diagnostics_state(None)
            self.live_status_panel.set_profile(profile)
            self.live_log_panel.set_profile(profile)
            self.profile_validated_badge.setText(
                f"Profile validated: {'yes' if profile.is_validated else 'no/unknown'}"
            )
            self.calibration_panel.set_profile_details(
                profile_id=profile.profile_id,
                status=profile.status,
                fixed_profile_path=profile.fixed_profile_path,
                digit_template_dir=profile.digit_template_dir,
                threshold=profile.ocr_threshold,
            )
            self._render_registry_entries()
            self._render_safety_chips()

        def _render_registry_entries(self) -> None:
            try:
                path = self.project_root / self.registry_path_input.text().strip()
                payload = json.loads(path.read_text(encoding="utf-8"))
                lines = []
                for entry in payload.get("profiles", []):
                    threshold = entry.get("digit_template_min_confidence", {}).get(
                        "buy.max_price", "default"
                    )
                    tolerance = entry.get("size_tolerance_px", payload.get("profile_size_tolerance_px", "default"))
                    lines.append(
                        f"{entry.get('profile_id')} | "
                        f"{entry.get('physical_client_width')}x{entry.get('physical_client_height')} | "
                        f"{entry.get('status')} | threshold={threshold} | tolerance={tolerance}px"
                    )
                self.calibration_panel.set_registry_entries(lines)
            except (OSError, json.JSONDecodeError):
                self.calibration_panel.set_registry_entries(["Registry unavailable."])

        def _render_benchmark_result(self, geometry: str) -> None:
            suffix = "1920x1080" if geometry == "1920x1080" else "1600x900_conf050"
            path = self.project_root / (
                f"exports/diagnostics/digit_template_benchmark_buy_max_price_{suffix}.json"
            )
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                self.benchmark_result_value.setText(f"Could not read benchmark JSON: {exc}")
                return
            text_accuracy = float(payload.get("exact_text_accuracy", 0.0))
            base_accuracy = float(payload.get("exact_base_value_accuracy", 0.0))
            false_accepts = int(payload.get("false_accept_count", 0))
            no_reads = int(payload.get("no_read_count", 0))
            passed = (
                text_accuracy >= 0.99
                and base_accuracy >= 0.99
                and false_accepts == 0
                and no_reads == 0
            )

            result = "PASS" if passed else "WARN/FAIL"
            self.benchmark_result_value.setText(
                f"{result} | images={payload.get('total_images')} | text={text_accuracy:.3f} | "
                f"base={base_accuracy:.3f} | false_accepts={false_accepts} | no_reads={no_reads} | "
                f"latency_ms={payload.get('average_latency_ms')}"
            )

        def _save_live_settings(self) -> None:
            try:
                self.live_config = self._collect_live_config()
                path = self.settings_store.save(self.live_config)
            except ValueError as exc:
                self.settings_status_label.setText(str(exc))
                return
            prefix = "Đã lưu" if self.live_config.language == "vi" else "Saved"
            self.settings_status_label.setText(f"{prefix}: {path}")

        def _reload_live_settings(self) -> None:
            try:
                self.live_config = self.settings_store.load()
            except ValueError as exc:
                self.settings_status_label.setText(str(exc))
                return
            self.live_config_panel.apply_live_config(self.live_config)
            self._apply_advanced_section_state(self.live_config)
            language_index = self.language_combo.findData(self.live_config.language)
            self.language_combo.setCurrentIndex(max(0, language_index))
            theme_index = self.theme_combo.findData(self.live_config.theme)
            self.theme_combo.setCurrentIndex(max(0, theme_index))
            self._apply_theme(self.live_config.theme)
            self.registry_path_input.setText(self.live_config.profile_registry)
            self.log_directory_input.setText(self.live_config.log_directory)
            self.diagnostics_directory_input.setText(self.live_config.diagnostics_directory)
            visibility_index = self.live_visibility_combo.findData(
                self.live_config.live_run_ui_visibility_mode
            )
            self.live_visibility_combo.setCurrentIndex(max(0, visibility_index))
            self.remember_visibility_checkbox.setChecked(
                self.live_config.remember_live_run_ui_visibility_choice
            )
            self.minimize_ui_checkbox.setChecked(self.live_config.minimize_ui_before_live_run)
            self.restore_ui_checkbox.setChecked(self.live_config.restore_ui_after_live_run)
            self.focus_game_checkbox.setChecked(self.live_config.focus_game_before_live_run)
            self.countdown_checkbox.setChecked(self.live_config.countdown_before_live_run)
            self.countdown_seconds_input.setText(str(self.live_config.countdown_seconds))
            self.require_admin_checkbox.setChecked(self.live_config.require_admin_for_live_runs)
            self.global_hotkey_checkbox.setChecked(self.live_config.enable_global_emergency_hotkey)
            self._render_hotkey_state()
            self._configure_emergency_hotkey(show_warning=False)
            self.apply_language(self.live_config.language)
            self.settings_status_label.setText(
                "Đã tải lại cài đặt."
                if self.live_config.language == "vi"
                else "Settings reloaded."
            )

        def _apply_advanced_section_state(self, config: LiveBuyUiConfig) -> None:
            state = config.run_section_states
            if state is None:
                state = config.advanced_sections_expanded
            if hasattr(self, "run_view"):
                self.run_view.apply_state(state)

        def _open_label_path(self, label: QLabel) -> None:
            value = str(label.property("fullPath") or label.text()).strip()
            self._open_path(None if value in {"", "-"} else self.project_root / value)

        def _open_path(self, path: Path | None) -> None:
            if path is None:
                self._show_live_error("No output path is available yet.")
                return
            target = path if path.is_absolute() else self.project_root / path
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

        def _on_compact_side_panel(self) -> None:
            self.resize(420, 860)
            screen = self.screen()
            if screen is not None:
                geometry = screen.availableGeometry()
                if geometry.width() >= 900:
                    self.move(geometry.right() - self.width() + 1, geometry.top())
            self._append_ui_event("UI_COMPACT_SIDE_PANEL_APPLIED", width=self.width(), height=self.height())

        def _on_change_hotkey(self) -> None:
            text, ok = QInputDialog.getText(
                self,
                "Emergency Stop hotkey",
                "Hotkey:",
                text=self.live_config.emergency_stop_hotkey,
            )
            if not ok:
                return
            try:
                parsed = parse_hotkey(text)
            except ValueError as exc:
                self._show_live_error(str(exc))
                return
            self.live_config.emergency_stop_hotkey = parsed.text
            self._configure_emergency_hotkey(show_warning=True)
            self._render_hotkey_state()

        def _configure_emergency_hotkey(self, *, show_warning: bool) -> None:
            enabled = self.global_hotkey_checkbox.isChecked()
            self.live_config.enable_global_emergency_hotkey = enabled
            self._show_hotkey_registration_warning = show_warning
            try:
                self.emergency_hotkey_manager.configure(
                    hotkey=self.live_config.emergency_stop_hotkey,
                    enable_global=enabled,
                )
            except ValueError as exc:
                if show_warning:
                    QMessageBox.warning(self, "Emergency Stop hotkey", str(exc))
                self._show_hotkey_registration_warning = False
                self._append_ui_event(
                    "EMERGENCY_HOTKEY_REGISTRATION_FAILED",
                    hotkey=self.live_config.emergency_stop_hotkey,
                    reason=str(exc),
                )

        def _render_hotkey_state(self) -> None:
            label = translate("hotkey.label", self.live_config.language)
            self.hotkey_value_label.setText(f"{label}: {self.live_config.emergency_stop_hotkey}")
            if hasattr(self, "run_view"):
                self.run_view.update_environment()

        def _set_chip(
            self,
            key: str,
            text: str,
            tone: str = "neutral",
            *,
            group: dict[str, QLabel] | None = None,
            tooltip: str | None = None,
        ) -> None:
            chip = (group or self.safety_chips).get(key)
            if chip is None:
                return
            class_name = {
                "success": "chipSuccess",
                "warning": "chipWarning",
                "danger": "chipDanger",
            }.get(tone, "chip")
            chip.setText(text)
            chip.setToolTip(tooltip or text)
            chip.setProperty("class", class_name)
            chip.style().unpolish(chip)
            chip.style().polish(chip)


        def _render_safety_chips(self) -> None:
            if hasattr(self, "run_view"):
                self.run_view.refresh_summaries()

        def _save_visible_live_log(self) -> None:
            default_path = self.project_root / self.live_config.log_directory / (
                f"ui_visible_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
            )
            path, _ = QFileDialog.getSaveFileName(
                self,
                "Save visible log",
                str(default_path),
                "Log files (*.log);;Text files (*.txt)",
            )
            if path:
                self.live_log_panel.save_visible_log(path)

        def _show_live_error(self, message: str) -> None:
            self.live_status_panel.last_error_value.setText(message)
            self.live_status_panel.safety_state_value.setText("BLOCKED")
            self.live_log_panel.append_stream(f"\n[UI] {message}\n", "stderr")
            self.live_log_panel.set_error(message)

        def _show_user_warning(self, title: str, message: str) -> None:
            QMessageBox.warning(self, title, message)


        def _append_ui_event(self, event_name: str, **metadata: Any) -> None:
            payload = {"event_type": event_name, **metadata}
            self.live_log_panel.append_stream(
                f"\n[UI_EVENT] {json.dumps(payload, ensure_ascii=False, sort_keys=True)}\n"
            )

        def _show_execute_blocked(self, reason_code: str, message: str) -> None:
            self._append_ui_event(
                "EXECUTE_PREFLIGHT_BLOCKED",
                reason_code=reason_code,
                message=message,
            )
            self._mark_execute_ack_attention(reason_code)
            self._show_live_error(f"{reason_code}: {message}")
            self._set_runtime_stage("BLOCKED", detail=reason_code, terminal=True)
            self._show_user_warning("Execute BUY blocked", message)

        def _mark_execute_ack_attention(self, reason_code: str) -> None:
            if not hasattr(self, "execute_safety_section"):
                return
            needs_execute_ack = reason_code == "EXECUTE_ACK_NOT_CHECKED"
            needs_submit_fast_ack = reason_code == "SUBMIT_FAST_ACK_NOT_CHECKED"
            for checkbox, attention in (
                (self.live_control_panel.execute_ack_checkbox, needs_execute_ack),
                (self.live_control_panel.submit_fast_skip_ack_checkbox, needs_submit_fast_ack),
            ):
                checkbox.setProperty("attention", bool(attention))
                checkbox.style().unpolish(checkbox)
                checkbox.style().polish(checkbox)
            if needs_execute_ack or needs_submit_fast_ack:
                self.execute_safety_section.set_expanded(True)
                self.run_tab.ensureWidgetVisible(self.execute_safety_section)
            if hasattr(self, "run_view"):
                self.run_view.show_execute_ack_attention(reason_code)

        def _on_arming_prompt_detected(self, phrase: str) -> None:
            if phrase == "ARM SINGLE BUY":
                self._append_ui_event("EXECUTE_ARMING_PROMPT_DETECTED")
            elif phrase == "ARM BUY MONITOR TEST":
                self._append_ui_event("MONITOR_TEST_ARMING_PROMPT_DETECTED")

        def _on_arming_phrase_sent(self) -> None:
            if self.current_process_kind == "execute":
                self._append_ui_event("EXECUTE_ARMING_SENT")
            elif self.current_process_kind == "monitor":
                self._append_ui_event("MONITOR_TEST_ARMING_SENT")
            self.live_log_panel.append_stream("\n[UI] Arming phrase sent for this run.\n")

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
            self.live_status_panel.set_idle()
            self.live_control_panel.set_live_running(False)
            self._set_runtime_stage("IDLE")
            self._render_profile_state()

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
