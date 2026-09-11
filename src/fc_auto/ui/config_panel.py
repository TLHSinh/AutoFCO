from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from fc_auto.domain.enums import ActionType, SpeedMode
from fc_auto.ui.advanced_settings_metadata import group_label, setting_metadata
from fc_auto.ui.widgets.safe_numeric_input import SafeComboBox

try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtCore import QTime, Qt
    from PySide6.QtWidgets import (
        QCheckBox,
        QComboBox,
        QDoubleSpinBox,
        QFormLayout,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QPushButton,
        QSpinBox,
        QTimeEdit,
        QVBoxLayout,
        QWidget,
    )

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent.
    Qt = None
    QTime = object  # type: ignore[assignment]
    QCheckBox = object  # type: ignore[assignment]
    QComboBox = object  # type: ignore[assignment]
    QDoubleSpinBox = object  # type: ignore[assignment]
    QFormLayout = object  # type: ignore[assignment]
    QGridLayout = object  # type: ignore[assignment]
    QGroupBox = object  # type: ignore[assignment]
    QHBoxLayout = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QLineEdit = object  # type: ignore[assignment]
    QPushButton = object  # type: ignore[assignment]
    QSpinBox = object  # type: ignore[assignment]
    QTimeEdit = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    QWidget = object  # type: ignore[assignment]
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

            self.workflow_type_combo = SafeComboBox()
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

            self.speed_mode_combo = SafeComboBox()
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


if PYSIDE_AVAILABLE:
    from fc_auto.ui.live_buy_models import (
        BUY_SPEED_PRESET_IDS,
        BUY_SPEED_PRESET_TIMINGS,
        SELL_SPEED_PRESET_TIMINGS,
        LiveBuyUiConfig,
        detect_workflow_speed_preset,
    )
    from fc_auto.ui.widgets.collapsible_section import CollapsibleSection
    from fc_auto.ui.widgets.safe_numeric_input import (
        SafeDoubleSpinBox,
        SafeSpinBox,
        SafeTimeEdit,
    )

    class LiveBuyConfigPanel(QGroupBox):  # type: ignore[misc]
        def __init__(self, config: LiveBuyUiConfig | None = None) -> None:
            super().__init__("BUY Configuration")
            self._language = "vi"
            self.advanced_setting_labels: dict[str, QLabel] = {}
            self.advanced_setting_widgets: dict[str, QWidget] = {}
            self.advanced_group_labels: dict[str, QLabel] = {}
            self._build_live_ui()
            self.apply_live_config(config or LiveBuyUiConfig())

        def collect_live_config(self, base: LiveBuyUiConfig | None = None) -> LiveBuyUiConfig:
            config = base or LiveBuyUiConfig()
            config.workflow = str(self.workflow_combo.currentData() or "buy")
            config.title_contains = self.title_input.text().strip()
            config.favorite_row_index = self.favorite_row_input.value()
            config.reset_window_start = self.reset_start_time.time().toString("HH:mm:ss")
            config.reset_window_end = self.reset_end_time.time().toString("HH:mm:ss")
            config.reset_ratio_min = self.reset_ratio_min_input.value()
            config.reset_ratio_max = self.reset_ratio_max_input.value()
            config.success_quantity_less_than = self.success_quantity_input.value()
            config.max_iterations_monitor = self.monitor_iterations_input.value()
            config.timeout_recovery_anchor_row_index = self.recovery_anchor_row_input.value()
            config.timeout_recovery_anchor_row_delay_ms = self.recovery_anchor_delay_input.value()
            config.timeout_recovery_target_row_delay_ms = self.recovery_target_delay_input.value()
            config.timeout_recovery_max_attempts = self.recovery_attempts_input.value()
            config.row_reload_on_reset_candidate_rejected = (
                self.reload_rejected_candidate_checkbox.isChecked()
            )
            config.foreground_acquire_timeout_ms = self.foreground_timeout_input.value()
            config.foreground_poll_ms = self.foreground_poll_input.value()
            config.foreground_stable_ms = self.foreground_stable_input.value()
            config.after_row_select_ms = self.after_row_select_input.value()
            config.after_open_click_ms = self.after_open_input.value()
            config.after_cancel_click_ms = self.after_cancel_input.value()
            if config.workflow == "sell":
                config.after_min_price_click_ms = self.after_max_price_input.value()
            else:
                config.after_max_price_click_ms = self.after_max_price_input.value()
            config.after_confirm_click_ms = self.after_confirm_input.value()
            config.post_submit_reopen_delay_ms = self.post_submit_reopen_input.value()
            config.post_submit_verify_timeout_ms = self.post_submit_timeout_input.value()
            config.post_submit_verify_poll_ms = self.post_submit_poll_input.value()
            config.order_row_ocr_retry_limit = self.order_row_retry_limit_input.value()
            config.order_row_ocr_retry_delay_ms = self.order_row_retry_input.value()
            config.speed_preset = detect_workflow_speed_preset(config)
            if config.workflow == "sell":
                config.sell_window_open_timeout_ms = self.buy_window_timeout_input.value()
            else:
                config.buy_window_open_timeout_ms = self.buy_window_timeout_input.value()
            config.ocr_retry_delay_ms = self.ocr_retry_input.value()
            config.loop_delay_ms = self.loop_delay_input.value()
            config.adaptive_pacing_enabled = self.adaptive_pacing_checkbox.isChecked()
            config.adaptive_pacing_fast_iterations = self.adaptive_fast_input.value()
            config.adaptive_pacing_slow_iterations = self.adaptive_slow_input.value()
            config.adaptive_pacing_slowdown_percent = self.adaptive_percent_input.value()
            if config.workflow == "sell":
                config.submit_fast_after_min_price_click_ms = self.submit_fast_wait_input.value()
            else:
                config.submit_fast_after_max_price_click_ms = self.submit_fast_wait_input.value()
            config.submit_fast_path = self.submit_fast_path_checkbox.isChecked()
            config.submit_fast_force_fast_timing = self.submit_fast_force_fast_checkbox.isChecked()
            config.submit_fast_defer_noncritical_flush = self.submit_fast_defer_flush_checkbox.isChecked()
            config.submit_fast_precompute_static_prechecks = (
                self.submit_fast_precompute_checkbox.isChecked()
            )
            config.submit_fast_skip_confirm_button_ready = (
                self.submit_fast_skip_ready_checkbox.isChecked()
            )
            config.allow_submit_fast_readiness_skip_under_50ms = (
                self.submit_fast_under_50_ack_checkbox.isChecked()
            )
            self._validate_visible_inputs(config)
            return config

        def apply_live_config(self, config: LiveBuyUiConfig) -> None:
            workflow_index = self.workflow_combo.findData(config.workflow)
            if workflow_index >= 0:
                self.workflow_combo.blockSignals(True)
                self.workflow_combo.setCurrentIndex(workflow_index)
                self.workflow_combo.blockSignals(False)
            self.title_input.setText(config.title_contains)
            self.favorite_row_input.setValue(config.favorite_row_index)
            self.reset_start_time.setTime(QTime.fromString(config.reset_window_start, "HH:mm:ss"))
            self.reset_end_time.setTime(QTime.fromString(config.reset_window_end, "HH:mm:ss"))
            self.reset_ratio_min_input.setValue(config.reset_ratio_min)
            self.reset_ratio_max_input.setValue(config.reset_ratio_max)
            self.success_quantity_input.setValue(config.success_quantity_less_than)
            self.monitor_iterations_input.setValue(config.max_iterations_monitor)
            values = {
                self.after_row_select_input: config.after_row_select_ms,
                self.after_open_input: config.after_open_click_ms,
                self.after_cancel_input: config.after_cancel_click_ms,
                self.after_max_price_input: (
                    config.after_min_price_click_ms
                    if config.workflow == "sell"
                    else config.after_max_price_click_ms
                ),
                self.after_confirm_input: config.after_confirm_click_ms,
                self.post_submit_reopen_input: config.post_submit_reopen_delay_ms,
                self.post_submit_timeout_input: config.post_submit_verify_timeout_ms,
                self.post_submit_poll_input: config.post_submit_verify_poll_ms,
                self.order_row_retry_limit_input: config.order_row_ocr_retry_limit,
                self.order_row_retry_input: config.order_row_ocr_retry_delay_ms,
                self.buy_window_timeout_input: (
                    config.sell_window_open_timeout_ms
                    if config.workflow == "sell"
                    else config.buy_window_open_timeout_ms
                ),
                self.ocr_retry_input: config.ocr_retry_delay_ms,
                self.loop_delay_input: config.loop_delay_ms,
                self.adaptive_fast_input: config.adaptive_pacing_fast_iterations,
                self.adaptive_slow_input: config.adaptive_pacing_slow_iterations,
                self.adaptive_percent_input: config.adaptive_pacing_slowdown_percent,
                self.submit_fast_wait_input: config.submit_fast_delay_ms,
                self.recovery_anchor_row_input: config.timeout_recovery_anchor_row_index,
                self.recovery_anchor_delay_input: config.timeout_recovery_anchor_row_delay_ms,
                self.recovery_target_delay_input: config.timeout_recovery_target_row_delay_ms,
                self.recovery_attempts_input: config.timeout_recovery_max_attempts,
                self.foreground_timeout_input: config.foreground_acquire_timeout_ms,
                self.foreground_poll_input: config.foreground_poll_ms,
                self.foreground_stable_input: config.foreground_stable_ms,
            }
            for widget, value in values.items():
                widget.setValue(value)
            self._sync_speed_preset_from_timings(preferred=config.speed_preset)
            self.adaptive_pacing_checkbox.setChecked(config.adaptive_pacing_enabled)
            self.reload_rejected_candidate_checkbox.setChecked(
                config.row_reload_on_reset_candidate_rejected
            )
            self.submit_fast_path_checkbox.setChecked(config.submit_fast_path)
            self.submit_fast_force_fast_checkbox.setChecked(config.submit_fast_force_fast_timing)
            self.submit_fast_defer_flush_checkbox.setChecked(
                config.submit_fast_defer_noncritical_flush
            )
            self.submit_fast_precompute_checkbox.setChecked(
                config.submit_fast_precompute_static_prechecks
            )
            self.submit_fast_skip_ready_checkbox.setChecked(
                config.submit_fast_skip_confirm_button_ready
            )
            self.submit_fast_under_50_ack_checkbox.setChecked(
                config.allow_submit_fast_readiness_skip_under_50ms
            )

        def set_live_editing_enabled(self, enabled: bool) -> None:
            for widget in self._live_edit_widgets:
                widget.setEnabled(enabled)

        def _build_live_ui(self) -> None:
            root = QVBoxLayout(self)
            root.setContentsMargins(8, 8, 8, 8)
            root.setSpacing(6)
            core = QGroupBox("Basic BUY setup")
            self.basic_group = core
            form = QFormLayout(core)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            self.workflow_combo = SafeComboBox()
            self.workflow_combo.addItem("BUY", "buy")
            self.workflow_combo.addItem("SELL", "sell")
            self.workflow_combo.setMaximumWidth(140)
            self.workflow_label = QLabel("Workflow")
            form.addRow(self.workflow_label, self.workflow_combo)
            self.title_input = QLineEdit()
            self.favorite_row_input = SafeSpinBox()
            self.favorite_row_input.setRange(1, 14)
            self.favorite_row_input.setMaximumWidth(86)
            self.favorite_row_label = QLabel("Favorite row")
            form.addRow(self.favorite_row_label, self.favorite_row_input)
            self.reset_start_time = SafeTimeEdit()
            self.reset_start_time.setDisplayFormat("HH:mm:ss")
            self.reset_start_time.setMaximumWidth(112)
            self.reset_start_label = QLabel("Reset window start")
            form.addRow(self.reset_start_label, self.reset_start_time)
            self.reset_end_time = SafeTimeEdit()
            self.reset_end_time.setDisplayFormat("HH:mm:ss")
            self.reset_end_time.setMaximumWidth(112)
            self.reset_end_label = QLabel("Reset window end")
            form.addRow(self.reset_end_label, self.reset_end_time)
            self.success_quantity_input = SafeSpinBox()
            self.success_quantity_input.setRange(1, 999)
            self.success_quantity_input.setMaximumWidth(86)
            self.success_quantity_label = QLabel("Success quantity less than")
            form.addRow(self.success_quantity_label, self.success_quantity_input)
            self.speed_preset_combo = SafeComboBox()
            self.speed_preset_combo.setMinimumWidth(0)
            self.speed_preset_combo.setMaximumWidth(230)
            for text, preset_id in (
                ("Speed 1 · Normal", "speed_1"),
                ("Speed 2 · Ultra fast", "speed_2"),
                ("Speed 3 · Fastest", "speed_3"),
                ("Custom", "custom"),
            ):
                self.speed_preset_combo.addItem(text, preset_id)
            self.speed_preset_label = QLabel("Speed")
            form.addRow(self.speed_preset_label, self.speed_preset_combo)
            self.speed_preset_hint = QLabel()
            self.speed_preset_hint.setObjectName("fieldHint")
            self.speed_preset_hint.setWordWrap(True)
            form.addRow(self.speed_preset_hint)
            quick_times = QGridLayout()
            self.next_10_minutes_button = QPushButton("Now to +10m")
            self.next_20_minutes_button = QPushButton("Now to +20m")
            self.current_minute_20_button = QPushButton("Minute start to +20m")
            for button in (
                self.next_10_minutes_button,
                self.next_20_minutes_button,
                self.current_minute_20_button,
            ):
                button.setObjectName("secondaryButton")
            self.next_10_minutes_button.setToolTip("Set reset window from now to ten minutes later.")
            self.next_20_minutes_button.setToolTip("Set reset window from now to twenty minutes later.")
            self.current_minute_20_button.setToolTip("Set start to the current minute and end twenty minutes later.")
            quick_times.addWidget(self.next_10_minutes_button, 0, 0)
            quick_times.addWidget(self.next_20_minutes_button, 1, 0)
            quick_times.addWidget(self.current_minute_20_button, 2, 0)
            self.quick_window_label = QLabel("Quick window")
            form.addRow(self.quick_window_label, quick_times)
            self.next_10_minutes_button.clicked.connect(lambda: self._set_relative_window(10, False))
            self.next_20_minutes_button.clicked.connect(lambda: self._set_relative_window(20, False))
            self.current_minute_20_button.clicked.connect(lambda: self._set_relative_window(20, True))
            self.reset_window_warning_label = QLabel("")
            self.reset_window_warning_label.setWordWrap(True)
            self.reset_window_warning_label.setProperty("class", "chip")
            self.window_status_label = QLabel("Window status")
            form.addRow(self.window_status_label, self.reset_window_warning_label)
            self.reset_start_time.timeChanged.connect(self._update_window_warning)
            self.reset_end_time.timeChanged.connect(self._update_window_warning)
            root.addWidget(core)

            reset_content = QWidget()
            reset_form = QFormLayout(reset_content)
            self.reset_form = reset_form
            reset_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            reset_form.addRow(self._group_heading("reset"))
            reset_form.addRow(self._setting_label("title_contains", self.title_input), self.title_input)
            self.reset_ratio_min_input = SafeDoubleSpinBox()
            self.reset_ratio_min_input.setRange(0.01, 100.0)
            self.reset_ratio_min_input.setDecimals(2)
            reset_form.addRow(
                self._setting_label("reset_ratio_min", self.reset_ratio_min_input),
                self.reset_ratio_min_input,
            )
            self.reset_ratio_max_input = SafeDoubleSpinBox()
            self.reset_ratio_max_input.setRange(0.01, 100.0)
            self.reset_ratio_max_input.setDecimals(2)
            reset_form.addRow(
                self._setting_label("reset_ratio_max", self.reset_ratio_max_input),
                self.reset_ratio_max_input,
            )
            self.monitor_iterations_input = SafeSpinBox()
            self.monitor_iterations_input.setRange(1, 1_000_000)
            reset_form.addRow(
                self._setting_label("max_iterations_monitor", self.monitor_iterations_input),
                self.monitor_iterations_input,
            )
            self.reset_validation_section = CollapsibleSection(
                "Advanced: Reset Validation", reset_content
            )
            root.addWidget(self.reset_validation_section)

            timing = QWidget()
            grid = QGridLayout(timing)
            self.timing_grid = grid
            self.timing_labels: dict[str, QLabel] = {}
            grid.setColumnStretch(1, 1)
            timing_groups = (
                ("action_timing", (
                    ("after_row_select_ms", "after_row_select_input", 0, 10000),
                    ("after_open_click_ms", "after_open_input", 0, 10000),
                    ("after_cancel_click_ms", "after_cancel_input", 0, 10000),
                    ("after_max_price_click_ms", "after_max_price_input", 0, 10000),
                    ("after_confirm_click_ms", "after_confirm_input", 0, 10000),
                )),
                ("verification", (
                    ("post_submit_reopen_delay_ms", "post_submit_reopen_input", 0, 10000),
                    ("post_submit_verify_timeout_ms", "post_submit_timeout_input", 100, 60000),
                    ("post_submit_verify_poll_ms", "post_submit_poll_input", 20, 10000),
                    ("order_row_ocr_retry_limit", "order_row_retry_limit_input", 1, 100),
                    ("order_row_ocr_retry_delay_ms", "order_row_retry_input", 0, 10000),
                )),
                ("ocr_loop", (
                    ("buy_window_open_timeout_ms", "buy_window_timeout_input", 100, 60000),
                    ("ocr_retry_delay_ms", "ocr_retry_input", 0, 10000),
                    ("loop_delay_ms", "loop_delay_input", 0, 10000),
                )),
            )
            timing_row = 0
            for category, fields in timing_groups:
                grid.addWidget(self._group_heading(category), timing_row, 0, 1, 2)
                timing_row += 1
                for metadata_key, name, minimum, maximum in fields:
                    widget = self._spin(minimum, maximum)
                    setattr(self, name, widget)
                    label_widget = self._setting_label(metadata_key, widget)
                    self.timing_labels[name] = label_widget
                    grid.addWidget(label_widget, timing_row, 0)
                    grid.addWidget(widget, timing_row, 1)
                    timing_row += 1
            adaptive_row = timing_row
            grid.addWidget(self._group_heading("adaptive"), adaptive_row, 0, 1, 2)
            adaptive_row += 1
            self.adaptive_pacing_checkbox = QCheckBox("Adaptive pacing")
            grid.addWidget(self.adaptive_pacing_checkbox, adaptive_row, 0, 1, 2)
            self.adaptive_fast_input = self._spin(1, 10000)
            self.adaptive_slow_input = self._spin(1, 10000)
            self.adaptive_percent_input = self._spin(100, 1000)
            self.adaptive_fast_label = self._setting_label(
                "adaptive_pacing_fast_iterations", self.adaptive_fast_input
            )
            grid.addWidget(self.adaptive_fast_label, adaptive_row + 1, 0)
            grid.addWidget(self.adaptive_fast_input, adaptive_row + 1, 1)
            self.adaptive_slow_label = self._setting_label(
                "adaptive_pacing_slow_iterations", self.adaptive_slow_input
            )
            grid.addWidget(self.adaptive_slow_label, adaptive_row + 2, 0)
            grid.addWidget(self.adaptive_slow_input, adaptive_row + 2, 1)
            self.adaptive_percent_label = self._setting_label(
                "adaptive_pacing_slowdown_percent", self.adaptive_percent_input
            )
            grid.addWidget(self.adaptive_percent_label, adaptive_row + 3, 0)
            grid.addWidget(self.adaptive_percent_input, adaptive_row + 3, 1)
            preset_row = QVBoxLayout()
            self.safe_preset_button = QPushButton("Safe default")
            self.fast_preset_button = QPushButton("Fast tested")
            self.laptop_preset_button = QPushButton("Laptop 1600x900 tested")
            for button in (self.safe_preset_button, self.fast_preset_button, self.laptop_preset_button):
                preset_row.addWidget(button)
            grid.addLayout(preset_row, adaptive_row + 4, 0, 1, 2)
            self.safe_preset_button.clicked.connect(self.apply_safe_preset)
            self.fast_preset_button.clicked.connect(self.apply_fast_preset)
            self.laptop_preset_button.clicked.connect(self.apply_laptop_preset)
            self.timing_section = CollapsibleSection("Advanced: Timing / Speed", timing)
            root.addWidget(self.timing_section)

            recovery_content = QWidget()
            recovery_form = QFormLayout(recovery_content)
            self.recovery_form = recovery_form
            recovery_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            self.recovery_anchor_row_input = self._spin(1, 14)
            self.recovery_anchor_delay_input = self._spin(0, 10000)
            self.recovery_target_delay_input = self._spin(0, 10000)
            self.recovery_attempts_input = self._spin(1, 1000)
            self.reload_rejected_candidate_checkbox = QCheckBox(
                "Reload row after rejected reset candidate"
            )
            self.foreground_timeout_input = self._spin(1, 60000)
            self.foreground_poll_input = self._spin(20, 10000)
            self.foreground_stable_input = self._spin(20, 60000)
            recovery_form.addRow(self._group_heading("recovery"))
            recovery_form.addRow(self._setting_label("timeout_recovery_anchor_row_index", self.recovery_anchor_row_input), self.recovery_anchor_row_input)
            recovery_form.addRow(self._setting_label("timeout_recovery_anchor_row_delay_ms", self.recovery_anchor_delay_input), self.recovery_anchor_delay_input)
            recovery_form.addRow(self._setting_label("timeout_recovery_target_row_delay_ms", self.recovery_target_delay_input), self.recovery_target_delay_input)
            recovery_form.addRow(self._setting_label("timeout_recovery_max_attempts", self.recovery_attempts_input), self.recovery_attempts_input)
            recovery_form.addRow(self.reload_rejected_candidate_checkbox)
            recovery_form.addRow(self._group_heading("foreground"))
            recovery_form.addRow(self._setting_label("foreground_acquire_timeout_ms", self.foreground_timeout_input), self.foreground_timeout_input)
            recovery_form.addRow(self._setting_label("foreground_poll_ms", self.foreground_poll_input), self.foreground_poll_input)
            recovery_form.addRow(self._setting_label("foreground_stable_ms", self.foreground_stable_input), self.foreground_stable_input)
            self.timeout_recovery_section = CollapsibleSection(
                "Advanced: Timeout Recovery", recovery_content
            )
            root.addWidget(self.timeout_recovery_section)

            submit_content = QWidget()
            submit_form = QFormLayout(submit_content)
            self.submit_form = submit_form
            submit_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            self.submit_fast_wait_input = self._spin(0, 10000)
            self.submit_fast_path_checkbox = QCheckBox("Enable submit-fast-path")
            self.submit_fast_force_fast_checkbox = QCheckBox("Force fast timing after reset")
            self.submit_fast_defer_flush_checkbox = QCheckBox("Defer noncritical flushes")
            self.submit_fast_precompute_checkbox = QCheckBox("Precompute static prechecks")
            self.submit_fast_skip_ready_checkbox = QCheckBox("Skip confirm-button readiness check")
            self.submit_fast_under_50_ack_checkbox = QCheckBox("Allow readiness skip below 50 ms")
            submit_form.addRow(self._group_heading("submit_fast"))
            submit_form.addRow(
                self._setting_label("submit_fast_after_max_price_click_ms", self.submit_fast_wait_input),
                self.submit_fast_wait_input,
            )
            for checkbox in (
                self.submit_fast_path_checkbox,
                self.submit_fast_force_fast_checkbox,
                self.submit_fast_defer_flush_checkbox,
                self.submit_fast_precompute_checkbox,
                self.submit_fast_skip_ready_checkbox,
                self.submit_fast_under_50_ack_checkbox,
            ):
                submit_form.addRow(checkbox)
            self.submit_fast_warning = QLabel()
            self.submit_fast_warning.setObjectName("advancedWarning")
            self.submit_fast_warning.setWordWrap(True)
            submit_form.addRow(self.submit_fast_warning)
            self.submit_fast_section = CollapsibleSection("Advanced: Submit-Fast", submit_content)
            root.addWidget(self.submit_fast_section)
            self._live_edit_widgets = [
                self.workflow_combo,
                self.title_input,
                self.favorite_row_input,
                self.reset_start_time,
                self.reset_end_time,
                self.success_quantity_input,
                self.speed_preset_combo,
                self.next_10_minutes_button,
                self.next_20_minutes_button,
                self.current_minute_20_button,
                self.reset_ratio_min_input,
                self.reset_ratio_max_input,
                self.monitor_iterations_input,
                self.recovery_anchor_row_input,
                self.recovery_anchor_delay_input,
                self.recovery_target_delay_input,
                self.recovery_attempts_input,
                self.reload_rejected_candidate_checkbox,
                self.foreground_timeout_input,
                self.foreground_poll_input,
                self.foreground_stable_input,
                self.after_row_select_input,
                self.after_open_input,
                self.after_cancel_input,
                self.after_max_price_input,
                self.after_confirm_input,
                self.post_submit_reopen_input,
                self.post_submit_timeout_input,
                self.post_submit_poll_input,
                self.order_row_retry_limit_input,
                self.order_row_retry_input,
                self.buy_window_timeout_input,
                self.ocr_retry_input,
                self.loop_delay_input,
                self.adaptive_pacing_checkbox,
                self.adaptive_fast_input,
                self.adaptive_slow_input,
                self.adaptive_percent_input,
                self.safe_preset_button,
                self.fast_preset_button,
                self.laptop_preset_button,
                self.submit_fast_wait_input,
                self.submit_fast_path_checkbox,
                self.submit_fast_force_fast_checkbox,
                self.submit_fast_defer_flush_checkbox,
                self.submit_fast_precompute_checkbox,
                self.submit_fast_skip_ready_checkbox,
                self.submit_fast_under_50_ack_checkbox,
            ]
            self._configure_units()
            self._apply_advanced_metadata()
            self.reset_ratio_min_input.valueChanged.connect(self._refresh_validation_state)
            self.reset_ratio_max_input.valueChanged.connect(self._refresh_validation_state)
            self.reset_start_time.timeChanged.connect(self._refresh_validation_state)
            self.reset_end_time.timeChanged.connect(self._refresh_validation_state)
            self.speed_preset_combo.currentIndexChanged.connect(self._on_speed_preset_changed)
            self.after_open_input.valueChanged.connect(self._sync_speed_preset_from_timings)
            self.after_cancel_input.valueChanged.connect(self._sync_speed_preset_from_timings)
            self.order_row_retry_input.valueChanged.connect(self._sync_speed_preset_from_timings)

        def retranslate_ui(self, translator: Any) -> None:
            vietnamese = translator("tab.run") == "Chạy"
            self._language = "vi" if vietnamese else "en"
            workflow = str(self.workflow_combo.currentData() or "buy").upper()
            self.setTitle(f"Cấu hình {workflow}" if vietnamese else f"{workflow} Configuration")
            self.basic_group.setTitle(
                f"Thiết lập {workflow} cơ bản" if vietnamese else f"Basic {workflow} setup"
            )
            self.workflow_label.setText("Loại lệnh" if vietnamese else "Workflow")
            self.favorite_row_label.setText(translator("field.favorite_row_compact"))
            self.reset_start_label.setText(translator("field.reset_start_compact"))
            self.reset_end_label.setText(translator("field.reset_end_compact"))
            self.success_quantity_label.setText(translator("field.success_quantity_compact"))
            self.speed_preset_label.setText(translator("field.speed"))
            selected_speed = self.speed_preset_combo.currentData()
            self.speed_preset_combo.blockSignals(True)
            self.speed_preset_combo.clear()
            for preset_id in (*BUY_SPEED_PRESET_IDS, "custom"):
                self.speed_preset_combo.addItem(translator(f"speed.{preset_id}"), preset_id)
            selected_index = self.speed_preset_combo.findData(selected_speed or "speed_1")
            self.speed_preset_combo.setCurrentIndex(max(0, selected_index))
            self.speed_preset_combo.blockSignals(False)
            self._update_speed_preset_hint()
            self.quick_window_label.setText("Cửa sổ nhanh" if vietnamese else "Quick window")
            self.window_status_label.setText("Trạng thái giờ" if vietnamese else "Window status")
            self.next_10_minutes_button.setText("Từ giờ +10p" if vietnamese else "Now +10m")
            self.next_20_minutes_button.setText("Từ giờ +20p" if vietnamese else "Now +20m")
            self.current_minute_20_button.setText(
                "Bắt đầu theo phút +20p" if vietnamese else "Minute start +20m"
            )
            self.timing_section.set_title(translator("advanced.timing"))
            self.reset_validation_section.set_title(translator("advanced.reset"))
            self.timeout_recovery_section.set_title(translator("advanced.recovery"))
            self.submit_fast_section.set_title(translator("advanced.submit_fast"))
            reset_labels = (
                ("Tiêu đề cửa sổ chứa", "Tỷ lệ reset tối thiểu", "Tỷ lệ reset tối đa", "Số vòng theo dõi tối đa")
                if vietnamese
                else ("Window title contains", "Reset ratio min", "Reset ratio max", "Monitor max iterations")
            )
            for field, text in zip(
                (
                    self.title_input,
                    self.reset_ratio_min_input,
                    self.reset_ratio_max_input,
                    self.monitor_iterations_input,
                ),
                reset_labels,
            ):
                label = self.reset_form.labelForField(field)
                if label is not None:
                    label.setText(text)

            price_name_vi = "giá tối thiểu" if workflow == "SELL" else "giá tối đa"
            price_name_en = "min-price" if workflow == "SELL" else "max-price"
            timing_vi = {
                "after_row_select_input": "Chờ chọn dòng",
                "after_open_input": f"Chờ mở {workflow}",
                "after_cancel_input": "Chờ sau hủy",
                "after_max_price_input": f"Chờ click {price_name_vi}",
                "after_confirm_input": "Chờ xác nhận",
                "post_submit_reopen_input": "Mở lại sau submit",
                "post_submit_timeout_input": "Timeout kiểm tra sau submit",
                "post_submit_poll_input": "Chu kỳ kiểm tra sau submit",
                "order_row_retry_limit_input": "Số lần đọc lại dòng lệnh",
                "order_row_retry_input": "Chờ đọc lại dòng lệnh",
                "buy_window_timeout_input": f"Timeout mở {workflow}",
                "ocr_retry_input": "Chờ thử lại OCR",
                "loop_delay_input": "Chờ mỗi vòng",
            }
            timing_en = {
                "after_row_select_input": "Row settle",
                "after_open_input": f"{workflow} open settle",
                "after_cancel_input": "Cancel settle",
                "after_max_price_input": f"{price_name_en.capitalize()} click settle",
                "after_confirm_input": "Confirm settle",
                "post_submit_reopen_input": "Post-submit reopen",
                "post_submit_timeout_input": "Post-submit timeout",
                "post_submit_poll_input": "Post-submit poll",
                "order_row_retry_limit_input": "Order-row retry limit",
                "order_row_retry_input": "Order-row retry",
                "buy_window_timeout_input": f"{workflow} open timeout",
                "ocr_retry_input": "OCR retry",
                "loop_delay_input": "Loop delay",
            }
            for name, label in self.timing_labels.items():
                label.setText((timing_vi if vietnamese else timing_en)[name])
            self.adaptive_pacing_checkbox.setText("Nhịp thích ứng" if vietnamese else "Adaptive pacing")
            self.adaptive_fast_label.setText("Số vòng nhanh" if vietnamese else "Fast iterations")
            self.adaptive_slow_label.setText("Số vòng chậm" if vietnamese else "Slow iterations")
            self.adaptive_percent_label.setText("Hệ số chậm %" if vietnamese else "Slow multiplier %")
            self.safe_preset_button.setText("Mặc định an toàn" if vietnamese else "Safe default")
            self.fast_preset_button.setText("Nhanh đã kiểm thử" if vietnamese else "Fast tested")
            self.laptop_preset_button.setText("Laptop 1600×900 đã kiểm thử" if vietnamese else "Laptop 1600x900 tested")

            recovery_labels = (
                ("Dòng neo", "Chờ dòng neo (ms)", "Chờ dòng mục tiêu (ms)", "Số lần tối đa", "Timeout foreground (ms)", "Chu kỳ foreground (ms)", "Ổn định foreground (ms)")
                if vietnamese
                else ("Anchor row", "Anchor row delay ms", "Target row delay ms", "Maximum attempts", "Foreground timeout ms", "Foreground poll ms", "Foreground stable ms")
            )
            for field, text in zip(
                (
                    self.recovery_anchor_row_input,
                    self.recovery_anchor_delay_input,
                    self.recovery_target_delay_input,
                    self.recovery_attempts_input,
                    self.foreground_timeout_input,
                    self.foreground_poll_input,
                    self.foreground_stable_input,
                ),
                recovery_labels,
            ):
                label = self.recovery_form.labelForField(field)
                if label is not None:
                    label.setText(text)
            self.reload_rejected_candidate_checkbox.setText(
                "Tải lại dòng khi ứng viên reset bị loại"
                if vietnamese
                else "Reload row after rejected reset candidate"
            )
            submit_wait_label = self.submit_form.labelForField(self.submit_fast_wait_input)
            if submit_wait_label is not None:
                submit_wait_label.setText("Chờ submit nhanh (ms)" if vietnamese else "Submit-fast wait ms")
            submit_labels = (
                (
                    "Bật submit nhanh",
                    "Buộc nhịp nhanh sau reset",
                    "Hoãn flush không quan trọng",
                    "Tính trước kiểm tra tĩnh",
                    "Bỏ kiểm tra nút xác nhận sẵn sàng",
                    "Cho phép bỏ kiểm tra dưới 50 ms",
                )
                if vietnamese
                else (
                    "Enable submit-fast-path",
                    "Force fast timing after reset",
                    "Defer noncritical flushes",
                    "Precompute static prechecks",
                    "Skip confirm-button readiness check",
                    "Allow readiness skip below 50 ms",
                )
            )
            for checkbox, text in zip(
                (
                    self.submit_fast_path_checkbox,
                    self.submit_fast_force_fast_checkbox,
                    self.submit_fast_defer_flush_checkbox,
                    self.submit_fast_precompute_checkbox,
                    self.submit_fast_skip_ready_checkbox,
                    self.submit_fast_under_50_ack_checkbox,
                ),
                submit_labels,
            ):
                checkbox.setText(text)
            self._apply_advanced_metadata()
            self.submit_fast_warning.setText(
                "Giảm latency nhưng có thể làm giảm khả năng chịu UI lag. Chỉ thay đổi khi bạn hiểu rõ workflow."
                if vietnamese
                else "Lower latency can reduce tolerance to UI lag. Change these values only when you understand the workflow."
            )
            self._update_window_warning()

        def apply_safe_preset(self) -> None:
            config = self.collect_live_config(LiveBuyUiConfig())
            config.after_row_select_ms = 1000
            config.after_open_click_ms = 500
            config.after_cancel_click_ms = 200
            config.after_max_price_click_ms = 50
            config.after_confirm_click_ms = 100
            config.post_submit_reopen_delay_ms = 200
            config.buy_window_open_timeout_ms = 4000
            config.ocr_retry_delay_ms = 50
            self.apply_live_config(config)

        def apply_fast_preset(self) -> None:
            config = self.collect_live_config(LiveBuyUiConfig())
            config.submit_fast_path = True
            config.submit_fast_after_max_price_click_ms = 20
            config.submit_fast_skip_confirm_button_ready = True
            config.allow_submit_fast_readiness_skip_under_50ms = True
            self.apply_live_config(config)

        def apply_laptop_preset(self) -> None:
            self.apply_fast_preset()

        def apply_speed_preset(self, preset_id: str) -> None:
            if preset_id not in BUY_SPEED_PRESET_IDS:
                return
            timings = (
                SELL_SPEED_PRESET_TIMINGS
                if self.workflow_combo.currentData() == "sell"
                else BUY_SPEED_PRESET_TIMINGS
            )[preset_id]
            widgets = (
                (self.after_open_input, timings["after_open_click_ms"]),
                (self.after_cancel_input, timings["after_cancel_click_ms"]),
                (self.order_row_retry_input, timings["order_row_ocr_retry_delay_ms"]),
            )
            for widget, value in widgets:
                widget.blockSignals(True)
                widget.setValue(value)
                widget.blockSignals(False)
            self._set_speed_combo_value(preset_id)
            self._update_speed_preset_hint()

        def _on_speed_preset_changed(self, _index: int) -> None:
            preset_id = str(self.speed_preset_combo.currentData() or "")
            if preset_id in BUY_SPEED_PRESET_IDS:
                self.apply_speed_preset(preset_id)
            else:
                self._update_speed_preset_hint()

        def _sync_speed_preset_from_timings(
            self,
            _value: int | None = None,
            *,
            preferred: str | None = None,
        ) -> None:
            current = LiveBuyUiConfig(
                after_open_click_ms=self.after_open_input.value(),
                after_cancel_click_ms=self.after_cancel_input.value(),
                order_row_ocr_retry_delay_ms=self.order_row_retry_input.value(),
            )
            current.workflow = str(self.workflow_combo.currentData() or "buy")
            detected = detect_workflow_speed_preset(current)
            selected = preferred if preferred == detected else detected
            self._set_speed_combo_value(selected)
            self._update_speed_preset_hint()

        def _set_speed_combo_value(self, preset_id: str) -> None:
            index = self.speed_preset_combo.findData(preset_id)
            if index < 0:
                index = self.speed_preset_combo.findData("custom")
            if index >= 0 and index != self.speed_preset_combo.currentIndex():
                self.speed_preset_combo.blockSignals(True)
                self.speed_preset_combo.setCurrentIndex(index)
                self.speed_preset_combo.blockSignals(False)

        def _update_speed_preset_hint(self) -> None:
            preset_id = str(self.speed_preset_combo.currentData() or "custom")
            values = (
                self.after_open_input.value(),
                self.after_cancel_input.value(),
                self.order_row_retry_input.value(),
            )
            workflow = str(self.workflow_combo.currentData() or "buy").upper()
            if self._language == "vi":
                names = {
                    "speed_1": "Ổn định",
                    "speed_2": "Siêu nhanh",
                    "speed_3": "Nhanh nhất",
                    "custom": "Tùy chỉnh",
                }
                warning = " Tốc độ cao giảm thời gian chờ UI game." if preset_id in {"speed_2", "speed_3"} else ""
                text = (
                    f"{names[preset_id]} · mở {workflow} {values[0]} ms · sau hủy {values[1]} ms · "
                    f"đọc lại {values[2]} ms.{warning}"
                )
            else:
                names = {
                    "speed_1": "Stable",
                    "speed_2": "Ultra fast",
                    "speed_3": "Fastest",
                    "custom": "Custom",
                }
                warning = " Faster modes reduce game UI settling time." if preset_id in {"speed_2", "speed_3"} else ""
                text = (
                    f"{names[preset_id]} · {workflow} open {values[0]} ms · after cancel {values[1]} ms · "
                    f"row retry {values[2]} ms.{warning}"
                )
            self.speed_preset_hint.setText(text)
            self.speed_preset_hint.setToolTip(text)

        def _spin(self, minimum: int, maximum: int) -> QSpinBox:
            widget = SafeSpinBox()
            widget.setRange(minimum, maximum)
            return widget

        def _setting_label(self, key: str, widget: QWidget) -> QLabel:
            label = QLabel()
            label.setObjectName("settingInfoLabel")
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
            self.advanced_setting_labels[key] = label
            self.advanced_setting_widgets[key] = widget
            return label

        def _group_heading(self, category: str) -> QLabel:
            label = QLabel()
            label.setObjectName("advancedGroupTitle")
            self.advanced_group_labels[category] = label
            return label

        def _apply_advanced_metadata(self) -> None:
            sell_selected = self.workflow_combo.currentData() == "sell"
            for key, label in self.advanced_setting_labels.items():
                metadata = setting_metadata(key)
                display_label = metadata.label(self._language)
                tooltip = metadata.tooltip(self._language)
                if sell_selected:
                    replacements = (
                        ("BUY", "SELL"),
                        ("giá tối đa", "giá tối thiểu"),
                        ("maximum-price", "minimum-price"),
                        ("maximum price", "minimum price"),
                        ("--after-max-price-click-ms", "--after-min-price-click-ms"),
                        ("--buy-window-open-timeout-ms", "--sell-window-open-timeout-ms"),
                        (
                            "--submit-fast-after-max-price-click-ms",
                            "--submit-fast-after-min-price-click-ms",
                        ),
                    )
                    for old, new in replacements:
                        display_label = display_label.replace(old, new)
                        tooltip = tooltip.replace(old, new)
                text = f"{display_label}  ⓘ"
                label.setText(text)
                label.setToolTip(tooltip)
                label.setAccessibleName(display_label)
                label.setAccessibleDescription(tooltip)
                widget = self.advanced_setting_widgets[key]
                widget.setToolTip(tooltip)
                widget.setAccessibleName(display_label)
                widget.setAccessibleDescription(tooltip)
            for category, label in self.advanced_group_labels.items():
                label.setText(group_label(category, self._language))

            checkbox_metadata = (
                (self.adaptive_pacing_checkbox, "adaptive_pacing_enabled"),
                (self.reload_rejected_candidate_checkbox, "row_reload_on_reset_candidate_rejected"),
                (self.submit_fast_path_checkbox, "submit_fast_path"),
                (self.submit_fast_force_fast_checkbox, "submit_fast_force_fast_timing"),
                (self.submit_fast_defer_flush_checkbox, "submit_fast_defer_noncritical_flush"),
                (self.submit_fast_precompute_checkbox, "submit_fast_precompute_static_prechecks"),
                (self.submit_fast_skip_ready_checkbox, "submit_fast_skip_confirm_button_ready"),
                (self.submit_fast_under_50_ack_checkbox, "allow_submit_fast_readiness_skip_under_50ms"),
            )
            for checkbox, key in checkbox_metadata:
                metadata = setting_metadata(key)
                tooltip = metadata.tooltip(self._language)
                checkbox.setText(f"{metadata.label(self._language)}  ⓘ")
                checkbox.setToolTip(tooltip)
                checkbox.setAccessibleDescription(tooltip)

        def _configure_units(self) -> None:
            for key, widget in self.advanced_setting_widgets.items():
                unit = setting_metadata(key).unit
                if unit and hasattr(widget, "setSuffix"):
                    widget.setSuffix(f" {unit}")

        def _refresh_validation_state(self, *_args: Any) -> None:
            reset_invalid = self.reset_start_time.time() == self.reset_end_time.time()
            ratio_invalid = self.reset_ratio_min_input.value() > self.reset_ratio_max_input.value()
            self._set_field_error(
                (self.reset_start_time, self.reset_end_time),
                reset_invalid,
            )
            self._set_field_error(
                (self.reset_ratio_min_input, self.reset_ratio_max_input),
                ratio_invalid,
            )

        def _set_field_error(self, widgets: tuple[QWidget, ...], invalid: bool) -> None:
            for widget in widgets:
                widget.setProperty("validationState", "error" if invalid else "valid")
                widget.style().unpolish(widget)
                widget.style().polish(widget)

        def _validate_visible_inputs(self, config: LiveBuyUiConfig) -> None:
            self._refresh_validation_state()
            if config.reset_window_start == config.reset_window_end:
                raise ValueError(
                    "Giờ bắt đầu và kết thúc khung reset phải khác nhau."
                    if self._language == "vi"
                    else "Reset window start and end must be different."
                )
            if config.reset_ratio_min > config.reset_ratio_max:
                raise ValueError(
                    "Tỷ lệ reset tối thiểu không được lớn hơn tỷ lệ tối đa."
                    if self._language == "vi"
                    else "Minimum reset ratio cannot exceed maximum reset ratio."
                )

        def _set_relative_window(self, minutes: int, floor_minute: bool) -> None:
            now = datetime.now().astimezone()
            if floor_minute:
                now = now.replace(second=0, microsecond=0)
            end = now + timedelta(minutes=minutes)
            self.reset_start_time.setTime(QTime(now.hour, now.minute, now.second))
            self.reset_end_time.setTime(QTime(end.hour, end.minute, end.second))

        def _update_window_warning(self) -> None:
            now = datetime.now().astimezone()
            current = now.hour * 3600 + now.minute * 60 + now.second
            start_time = self.reset_start_time.time()
            end_time = self.reset_end_time.time()
            start = start_time.hour() * 3600 + start_time.minute() * 60 + start_time.second()
            end = end_time.hour() * 3600 + end_time.minute() * 60 + end_time.second()
            valid = start != end
            active = valid and (
                start <= current < end if start < end else current >= start or current < end
            )
            if self._language == "vi":
                text = "Trong giờ" if active else "Ngoài giờ" if valid else "Không hợp lệ"
                tooltip = (
                    "Thời gian hiện tại nằm trong cửa sổ reset đã nhập."
                    if active
                    else (
                        "Thời gian hiện tại nằm ngoài cửa sổ reset; CLI sẽ chờ đến giờ bắt đầu hoặc dừng an toàn nếu cửa sổ đã qua."
                        if valid
                        else "Giờ bắt đầu và kết thúc phải khác nhau."
                    )
                )
            else:
                text = "Inside window" if active else "Outside window" if valid else "Invalid"
                tooltip = (
                    "Current local time is inside the configured reset window."
                    if active
                    else (
                        "Current local time is outside the reset window; the CLI will wait for start or stop safely if the window has passed."
                        if valid
                        else "Reset start and end must be different."
                    )
                )
            self.reset_window_warning_label.setText(text)
            self.reset_window_warning_label.setToolTip(tooltip)
            self.reset_window_warning_label.setProperty(
                "class", "chipSuccess" if active else "chipWarning" if valid else "chipDanger"
            )
            self.reset_window_warning_label.style().unpolish(self.reset_window_warning_label)
            self.reset_window_warning_label.style().polish(self.reset_window_warning_label)

else:

    class LiveBuyConfigPanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create LiveBuyConfigPanel.") from _PYSIDE_IMPORT_ERROR
