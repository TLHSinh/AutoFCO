from __future__ import annotations

from typing import Any

from fc_auto.ui.i18n import translate
from fc_auto.ui.theme import UI_METRICS
from fc_auto.ui.widgets.collapsible_card import CollapsibleCard
from fc_auto.ui.widgets.key_value_panel import KeyValuePanel
from fc_auto.ui.widgets.responsive_layout import FormItem, ResponsiveForm, ResponsiveGrid

try:  # pragma: no cover - import availability is environment-dependent.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QCheckBox,
        QGridLayout,
        QHBoxLayout,
        QLabel,
        QMenu,
        QPushButton,
        QScrollArea,
        QSizePolicy,
        QTextEdit,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    Qt = None
    QCheckBox = object  # type: ignore[assignment]
    QGridLayout = object  # type: ignore[assignment]
    QHBoxLayout = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QMenu = object  # type: ignore[assignment]
    QPushButton = object  # type: ignore[assignment]
    QScrollArea = object  # type: ignore[assignment]
    QSizePolicy = object  # type: ignore[assignment]
    QTextEdit = object  # type: ignore[assignment]
    QToolButton = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    QWidget = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


RUN_CARD_ORDER = (
    "quick_start",
    "execute_safety",
    "buy_setup",
    "environment",
    "live_behavior",
    "live_status",
    "workflow_steps",
    "timing",
    "reset_validation",
    "recovery",
    "submit_fast",
    "logs_output",
    "command_details",
)

DEFAULT_CARD_STATE = {
    key: key in {"quick_start", "execute_safety", "buy_setup"} for key in RUN_CARD_ORDER
}


if PYSIDE_AVAILABLE:

    class RunTabView(QScrollArea):  # type: ignore[misc]
        """UI V2 Run page; workflow behavior remains owned by MainWindow."""

        def __init__(self, owner: Any) -> None:
            super().__init__()
            self.owner = owner
            self.cards: dict[str, CollapsibleCard] = {}
            self._responsive_grids: list[ResponsiveGrid] = []
            self._responsive_forms: list[ResponsiveForm] = []
            self._key_value_panels: list[KeyValuePanel] = []
            self._mode = "compact"

            self.setWidgetResizable(True)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setFrameShape(QScrollArea.Shape.NoFrame)
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)

            self.page = QWidget()
            self.page.setObjectName("runV2Page")
            self.page.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Maximum)
            self.layout_root = QVBoxLayout(self.page)
            self.layout_root.setContentsMargins(6, 6, 6, 8)
            self.layout_root.setSpacing(6)

            self._build_page_menu()
            self._build_cards()
            self._connect_summary_sources()
            self._configure_tab_order()
            self.layout_root.addStretch(1)
            self.setWidget(self.page)
            self.reflow(420)
            self.refresh_summaries()

        def _build_page_menu(self) -> None:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            self.layout_menu_button = QToolButton()
            self.layout_menu_button.setObjectName("runLayoutMenuButton")
            self.layout_menu_button.setText("Layout ▾")
            self.layout_menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self.layout_menu_button.setAccessibleName("Run layout options")
            self.layout_menu_button.setAccessibleDescription(
                "Open Run tab layout controls."
            )
            self.layout_menu = QMenu(self.layout_menu_button)
            self.collapse_all_action = self.layout_menu.addAction("Collapse all")
            self.basic_layout_action = self.layout_menu.addAction("Basic layout")
            self.expand_all_action = self.layout_menu.addAction("Expand all")
            self.reset_layout_action = self.layout_menu.addAction("Reset layout")
            self.layout_menu_button.setMenu(self.layout_menu)
            row.addWidget(self.layout_menu_button)
            row.addStretch(1)
            self.runtime_indicator_label = QLabel("Idle")
            self.runtime_indicator_label.setObjectName("runtimeIndicator")
            self.runtime_indicator_label.setProperty("state", "idle")
            self.runtime_indicator_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.runtime_indicator_label.setSizePolicy(
                QSizePolicy.Policy.Maximum,
                QSizePolicy.Policy.Fixed,
            )
            self.runtime_indicator_label.setAccessibleName("Run runtime indicator")
            self.runtime_indicator_label.setAccessibleDescription("Current live run stage.")
            row.addWidget(self.runtime_indicator_label, 0, Qt.AlignmentFlag.AlignRight)
            self.layout_root.addLayout(row)

            self.collapse_all_action.triggered.connect(self.collapse_all)
            self.basic_layout_action.triggered.connect(self.basic_layout)
            self.expand_all_action.triggered.connect(self.expand_all)
            self.reset_layout_action.triggered.connect(self.reset_layout)

        def update_runtime_indicator(self, text: str, tooltip: str, state: str) -> None:
            self.runtime_indicator_label.setText(text)
            self.runtime_indicator_label.setToolTip(tooltip)
            self.runtime_indicator_label.setAccessibleDescription(tooltip)
            self.runtime_indicator_label.setProperty("state", state)
            self.runtime_indicator_label.style().unpolish(self.runtime_indicator_label)
            self.runtime_indicator_label.style().polish(self.runtime_indicator_label)

        def _add_card(
            self,
            key: str,
            title: str,
            content: QWidget,
            *,
            expanded: bool | None = None,
            summary: str = "",
        ) -> CollapsibleCard:
            card = CollapsibleCard(
                title,
                content,
                expanded=DEFAULT_CARD_STATE[key] if expanded is None else expanded,
                summary=summary,
            )
            card.toggled.connect(lambda _checked, name=key: self.owner._remember_run_section_state(name))
            self.cards[key] = card
            self.layout_root.addWidget(card)
            return card

        def _build_cards(self) -> None:
            self._build_quick_start()
            self._build_execute_safety()
            self._build_buy_setup()
            self._build_environment()
            self._build_live_behavior()
            self._build_live_status()
            self._build_workflow_steps()
            self._build_advanced_cards()
            self._build_logs_output()
            self._build_command_details()

        def _build_quick_start(self) -> None:
            owner = self.owner
            owner.run_normalize_button = QPushButton()
            owner.run_inspect_button = QPushButton()
            owner.run_focus_game_button = QPushButton()
            for button in (
                owner.run_normalize_button,
                owner.run_inspect_button,
                owner.run_focus_game_button,
            ):
                button.setObjectName("utilityButton")
            owner.live_control_panel.monitor_button.setObjectName("primaryButton")
            owner.live_control_panel.execute_button.setObjectName("dangerButton")
            owner.live_control_panel.stop_live_button.setObjectName("secondaryButton")
            owner.live_control_panel.emergency_stop_live_button.setObjectName("emergencyButton")

            self.quick_environment_grid = ResponsiveGrid(
                (owner.run_normalize_button, owner.run_inspect_button, owner.run_focus_game_button)
            )
            self.quick_run_grid = ResponsiveGrid(
                (owner.live_control_panel.monitor_button, owner.live_control_panel.execute_button)
            )
            self.quick_process_grid = ResponsiveGrid(
                (owner.live_control_panel.stop_live_button, owner.live_control_panel.emergency_stop_live_button)
            )
            self.quick_grid = self.quick_environment_grid
            self._responsive_grids.extend(
                (self.quick_environment_grid, self.quick_run_grid, self.quick_process_grid)
            )
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(UI_METRICS.space_sm)
            self.quick_group_labels = [QLabel() for _ in range(3)]
            for label, grid in zip(
                self.quick_group_labels,
                (self.quick_environment_grid, self.quick_run_grid, self.quick_process_grid),
            ):
                label.setObjectName("groupCaption")
                layout.addWidget(label)
                layout.addWidget(grid)
            self.next_action_label = QLabel()
            self.next_action_label.setObjectName("nextActionHelper")
            self.next_action_label.setWordWrap(True)
            self.next_action_label.setAccessibleName("Recommended next action")
            layout.addWidget(self.next_action_label)
            card = self._add_card("quick_start", "Quick Start", content, summary="Ready")
            owner.quick_controls_section = card
            owner.live_control_panel.emergency_stop_live_button.setToolTip(
                "Alt+S remains available even when this section is collapsed or the UI is not focused."
            )

        def _build_buy_setup(self) -> None:
            panel = self.owner.live_config_panel
            self.buy_form = ResponsiveForm(
                (
                    FormItem(panel.favorite_row_label, panel.favorite_row_input),
                    FormItem(panel.reset_start_label, panel.reset_start_time),
                    FormItem(panel.reset_end_label, panel.reset_end_time),
                    FormItem(panel.success_quantity_label, panel.success_quantity_input),
                )
            )
            self._responsive_forms.append(self.buy_form)
            panel.favorite_row_input.setToolTip(
                "Semantic target: favorite.player_row_NN from the selected fixed profile."
            )
            panel.success_quantity_input.setToolTip(
                "Post-submit verification succeeds only when order quantity is below this value."
            )
            for field in (
                panel.favorite_row_input,
                panel.reset_start_time,
                panel.reset_end_time,
                panel.success_quantity_input,
            ):
                field.setFixedHeight(UI_METRICS.control_height)
            panel.favorite_row_input.setMaximumWidth(78)
            panel.success_quantity_input.setMaximumWidth(92)
            panel.reset_start_time.setMaximumWidth(116)
            panel.reset_end_time.setMaximumWidth(116)

            self.quick_window_grid = ResponsiveGrid(
                (
                    panel.next_10_minutes_button,
                    panel.next_20_minutes_button,
                    panel.current_minute_20_button,
                )
            )
            self._responsive_grids.append(self.quick_window_grid)
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(6)
            layout.addWidget(self.buy_form)
            layout.addWidget(self.quick_window_grid)
            panel.reset_window_warning_label.setObjectName("statusBadge")
            panel.reset_window_warning_label.setWordWrap(True)
            panel.reset_window_warning_label.setSizePolicy(
                QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
            )
            layout.addWidget(panel.reset_window_warning_label)
            card = self._add_card("buy_setup", "BUY Setup", content)
            self.owner.basic_buy_setup_section = card

        def _build_environment(self) -> None:
            owner = self.owner
            owner.admin_banner = QLabel()
            owner.admin_banner.setWordWrap(True)
            owner.admin_banner.setObjectName("adminWarningBanner")
            owner.run_restart_admin_button = QPushButton()

            self.environment_values = {
                key: QLabel("-")
                for key in (
                    "admin",
                    "geometry",
                    "profile",
                    "status",
                    "match",
                    "measured",
                    "canonical",
                    "delta",
                    "tolerance",
                    "ocr",
                    "confidence",
                    "hotkey",
                )
            }
            self.environment_panel = KeyValuePanel(
                (
                    ("Admin", self.environment_values["admin"]),
                    ("Profile", self.environment_values["profile"]),
                    ("Status", self.environment_values["status"]),
                    ("Match", self.environment_values["match"]),
                    ("Measured", self.environment_values["measured"]),
                    ("OCR", self.environment_values["ocr"]),
                    ("Confidence", self.environment_values["confidence"]),
                    ("Hotkey", self.environment_values["hotkey"]),
                )
            )
            self._key_value_panels.append(self.environment_panel)
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(6)
            layout.addWidget(owner.admin_banner)
            layout.addWidget(owner.run_restart_admin_button)
            layout.addWidget(self.environment_panel)
            self._add_card(
                "environment",
                "Environment / Profile",
                content,
                summary="Profile not inspected",
            )

        def _build_live_behavior(self) -> None:
            owner = self.owner
            owner.live_visibility_label = QLabel("Live UI")
            owner.countdown_seconds_label = QLabel("Countdown seconds")
            self.live_behavior_form = ResponsiveForm(
                (
                    FormItem(owner.live_visibility_label, owner.live_visibility_combo),
                    FormItem(owner.countdown_seconds_label, owner.countdown_seconds_input),
                )
            )
            self._responsive_forms.append(self.live_behavior_form)
            owner.keep_visible_warning_label = QLabel()
            owner.keep_visible_warning_label.setWordWrap(True)
            owner.keep_visible_warning_label.setObjectName("inlineWarningLabel")
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(5)
            layout.addWidget(self.live_behavior_form)
            for widget in (
                owner.remember_visibility_checkbox,
                owner.focus_game_checkbox,
                owner.countdown_checkbox,
                owner.restore_ui_checkbox,
                owner.require_admin_checkbox,
            ):
                layout.addWidget(widget)
            owner.minimize_ui_checkbox.hide()
            layout.addWidget(owner.keep_visible_warning_label)
            card = self._add_card("live_behavior", "Live Run Behavior", content)
            owner.live_visibility_section = card

        def _build_execute_safety(self) -> None:
            control = self.owner.live_control_panel
            self.ack_state_labels: dict[QCheckBox, QLabel] = {}
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(6)
            layout.addWidget(control.submit_token_status_label)
            control.submit_token_policy_label.setVisible(False)
            self.token_policy_button = QToolButton()
            self.token_policy_button.setText("Show token policy")
            self.token_policy_button.setCheckable(True)
            self.token_policy_button.toggled.connect(control.submit_token_policy_label.setVisible)
            layout.addWidget(self.token_policy_button)
            layout.addWidget(control.submit_token_policy_label)
            for checkbox, label in (
                (control.execute_ack_checkbox, control.execute_ack_label),
                (control.submit_fast_skip_ack_checkbox, control.submit_fast_skip_ack_label),
            ):
                row_widget = QWidget()
                row_widget.setObjectName("acknowledgementRow")
                row = QHBoxLayout(row_widget)
                row.setContentsMargins(6, 4, 6, 4)
                row.setSpacing(8)
                checkbox.setMinimumSize(28, 28)
                checkbox.setAccessibleName(label.text())
                label.setWordWrap(True)
                label.setBuddy(checkbox)
                row.addWidget(checkbox, 0, Qt.AlignmentFlag.AlignTop)
                row.addWidget(label, 1)
                state_label = QLabel()
                state_label.setObjectName("inlineStateBadge")
                state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.ack_state_labels[checkbox] = state_label
                row.addWidget(state_label, 0, Qt.AlignmentFlag.AlignTop)
                layout.addWidget(row_widget)
                if checkbox is control.execute_ack_checkbox:
                    self.execute_ack_row = row_widget
                else:
                    self.submit_fast_ack_row = row_widget
            self.execute_inline_warning = QLabel()
            self.execute_inline_warning.setObjectName("executeInlineWarning")
            self.execute_inline_warning.setWordWrap(True)
            self.execute_inline_warning.hide()
            layout.addWidget(self.execute_inline_warning)
            card = self._add_card("execute_safety", "Execute Safety", content, summary="2 checks")
            self.owner.execute_safety_section = card
            self.owner.execute_ack_container = content

        def _build_live_status(self) -> None:
            status = self.owner.live_status_panel
            self.live_status_values = {
                key: QLabel("-")
                for key in (
                    "process",
                    "workflow",
                    "last_price",
                    "current_price",
                    "latest_event",
                    "last_error",
                    "stop_reason",
                    "final_result",
                )
            }
            self.status_key_values = KeyValuePanel(
                (
                    ("Process", self.live_status_values["process"]),
                    ("Workflow", self.live_status_values["workflow"]),
                    ("Last price", self.live_status_values["last_price"]),
                    ("Current price", self.live_status_values["current_price"]),
                    ("Latest event", self.live_status_values["latest_event"]),
                    ("Last error", self.live_status_values["last_error"]),
                    ("Stop reason", self.live_status_values["stop_reason"]),
                    ("Final result", self.live_status_values["final_result"]),
                )
            )
            self._key_value_panels.append(self.status_key_values)
            card = self._add_card("live_status", "Live Status", self.status_key_values, summary="Idle")
            self.owner.live_status_section = card

        def _build_workflow_steps(self) -> None:
            owner = self.owner
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(4)
            owner.live_buy_step_labels = [QLabel() for _ in range(5)]
            for label in owner.live_buy_step_labels:
                label.setWordWrap(True)
                label.setObjectName("workflowStep")
                label.setAccessibleName("BUY workflow step")
                layout.addWidget(label)
            owner.admin_status_badge = QLabel()
            owner.current_mode_badge = QLabel("Monitor-Test / Execute BUY")
            owner.window_normalized_badge = QLabel("-")
            owner.geometry_inspected_badge = QLabel("-")
            owner.ocr_benchmark_badge = QLabel("-")
            owner.profile_validated_badge = QLabel("-")
            owner.monitor_result_badge = QLabel("-")
            owner.execute_armed_badge = QLabel("-")
            card = self._add_card("workflow_steps", "BUY Workflow Steps", content, summary="0/5")
            owner.live_buy_steps_section = card

        def _build_advanced_cards(self) -> None:
            panel = self.owner.live_config_panel
            cards = (
                ("timing", "Timing & Speed", panel.timing_section.content),
                ("reset_validation", "Reset Validation", panel.reset_validation_section.content),
                ("recovery", "Recovery", panel.timeout_recovery_section.content),
                ("submit_fast", "Submit-Fast", panel.submit_fast_section.content),
            )
            for key, title, content in cards:
                card = self._add_card(key, title, content, summary="-")
                if key == "timing":
                    panel.timing_section = card
                elif key == "reset_validation":
                    panel.reset_validation_section = card
                elif key == "recovery":
                    panel.timeout_recovery_section = card
                else:
                    panel.submit_fast_section = card

        def _build_logs_output(self) -> None:
            owner = self.owner
            owner.run_copy_command_button = QPushButton()
            owner.run_open_logs_button = QPushButton()
            owner.run_open_diagnostics_button = QPushButton()
            self.logs_grid = ResponsiveGrid(
                (
                    owner.run_copy_command_button,
                    owner.run_open_logs_button,
                    owner.run_open_diagnostics_button,
                )
            )
            self._responsive_grids.append(self.logs_grid)
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            owner.run_event_log_path = QLabel("-")
            owner.run_price_log_path = QLabel("-")
            owner.run_result_json_path = QLabel("-")
            self.output_paths = KeyValuePanel(
                (
                    ("Event log", owner.run_event_log_path),
                    ("Price log", owner.run_price_log_path),
                    ("Result JSON", owner.run_result_json_path),
                )
            )
            self._key_value_panels.append(self.output_paths)
            layout.addWidget(self.output_paths)
            layout.addWidget(self.logs_grid)
            card = self._add_card("logs_output", "Logs & Output", content, summary="No logs yet")
            owner.logs_output_section = card

        def _build_command_details(self) -> None:
            owner = self.owner
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(5)
            owner.run_safety_label = QLabel("BUY SUBMIT BLOCKED")
            owner.run_safety_label.setObjectName("runSafetyLabel")
            owner.command_summary_label = QLabel("No command prepared.")
            owner.command_summary_label.setWordWrap(True)
            owner.command_summary_label.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
            )
            owner.run_show_full_command_button = QPushButton("Show full command")
            owner.run_command_preview = QTextEdit()
            owner.run_command_preview.setReadOnly(True)
            owner.run_command_preview.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
            owner.run_command_preview.setMinimumWidth(0)
            owner.run_command_preview.setMinimumHeight(52)
            owner.run_command_preview.setVisible(False)
            owner.run_show_full_command_button.setCheckable(True)
            owner.run_show_full_command_button.toggled.connect(owner.run_command_preview.setVisible)
            layout.addWidget(owner.run_safety_label)
            layout.addWidget(owner.command_summary_label)
            layout.addWidget(owner.run_show_full_command_button)
            layout.addWidget(owner.run_command_preview)
            card = self._add_card("command_details", "Command Details", content, summary="No command")
            owner.command_preview_section = card

        def _connect_summary_sources(self) -> None:
            panel = self.owner.live_config_panel
            control = self.owner.live_control_panel
            for signal in (
                panel.favorite_row_input.valueChanged,
                panel.success_quantity_input.valueChanged,
                panel.reset_start_time.timeChanged,
                panel.reset_end_time.timeChanged,
                panel.reset_ratio_min_input.valueChanged,
                panel.reset_ratio_max_input.valueChanged,
                panel.recovery_anchor_row_input.valueChanged,
                panel.recovery_target_delay_input.valueChanged,
                panel.submit_fast_wait_input.valueChanged,
                panel.adaptive_pacing_checkbox.toggled,
                panel.reload_rejected_candidate_checkbox.toggled,
                panel.submit_fast_path_checkbox.toggled,
                panel.submit_fast_skip_ready_checkbox.toggled,
                control.execute_ack_checkbox.toggled,
                control.submit_fast_skip_ack_checkbox.toggled,
                self.owner.live_visibility_combo.currentIndexChanged,
            ):
                signal.connect(lambda *_args: self.refresh_summaries())

        def _configure_tab_order(self) -> None:
            owner = self.owner
            controls = (
                owner.run_normalize_button,
                owner.run_inspect_button,
                owner.run_focus_game_button,
                owner.live_control_panel.monitor_button,
                owner.live_control_panel.execute_button,
                owner.live_control_panel.stop_live_button,
                owner.live_control_panel.emergency_stop_live_button,
                owner.live_config_panel.favorite_row_input,
                owner.live_config_panel.reset_start_time,
                owner.live_config_panel.reset_end_time,
                owner.live_config_panel.success_quantity_input,
                owner.live_control_panel.execute_ack_checkbox,
                owner.live_control_panel.submit_fast_skip_ack_checkbox,
            )
            for first, second in zip(controls, controls[1:]):
                QWidget.setTabOrder(first, second)

        def refresh_summaries(self) -> None:
            self.update_buy_setup_summary()
            self.update_environment()
            self.update_live_behavior_summary()
            self.update_execute_safety_summary()
            self.update_live_status_summary()
            self.update_workflow_steps()
            self.update_advanced_summaries()
            self.update_logs_summary()
            self.update_next_action()

        def update_buy_setup_summary(self) -> None:
            panel = self.owner.live_config_panel
            start = panel.reset_start_time.time().toString("HH:mm")
            end = panel.reset_end_time.time().toString("HH:mm")
            summary = f"Row {panel.favorite_row_input.value()} · {start}–{end}"
            status_class = panel.reset_window_warning_label.property("class")
            self.cards["buy_setup"].set_summary(
                summary,
                tone=(
                    "danger"
                    if status_class == "chipDanger"
                    else "warning"
                    if status_class == "chipWarning"
                    else "success"
                ),
            )

        def update_live_behavior_summary(self) -> None:
            text = self.owner.live_visibility_combo.currentText() or "-"
            self.cards["live_behavior"].set_summary(text)

        def update_execute_safety_summary(self) -> None:
            control = self.owner.live_control_panel
            panel = self.owner.live_config_panel
            missing = int(not control.execute_ack_checkbox.isChecked())
            if panel.submit_fast_skip_ready_checkbox.isChecked():
                missing += int(not control.submit_fast_skip_ack_checkbox.isChecked())
            if missing:
                text = (
                    f"Thiếu {missing} xác nhận"
                    if self.owner.live_config.language == "vi"
                    else f"{missing} acknowledgement{'s' if missing != 1 else ''} missing"
                )
                self.cards["execute_safety"].set_summary(text, tone="warning")
            else:
                text = "Sẵn sàng" if self.owner.live_config.language == "vi" else "Ready"
                self.cards["execute_safety"].set_summary(text, tone="success")
            vi = self.owner.live_config.language == "vi"
            for checkbox, label in self.ack_state_labels.items():
                checked = checkbox.isChecked()
                label.setText(
                    ("Đã xác nhận" if checked else "Chưa xác nhận")
                    if vi
                    else ("Confirmed" if checked else "Not confirmed")
                )
                label.setProperty("state", "success" if checked else "warning")
                label.style().unpolish(label)
                label.style().polish(label)

        def update_advanced_summaries(self) -> None:
            panel = self.owner.live_config_panel
            timing = (
                f"Adaptive {panel.adaptive_fast_input.value()}/{panel.adaptive_slow_input.value()}"
                if panel.adaptive_pacing_checkbox.isChecked()
                else f"Open {panel.after_open_input.value()} ms"
            )
            self.cards["timing"].set_summary(timing)
            self.cards["reset_validation"].set_summary(
                f"{panel.reset_ratio_min_input.value():.2f}–{panel.reset_ratio_max_input.value():.2f}"
            )
            target = panel.favorite_row_input.value()
            recovery = f"Row {panel.recovery_anchor_row_input.value()} → {target}"
            self.cards["recovery"].set_summary(recovery)
            if panel.submit_fast_path_checkbox.isChecked():
                suffix = " · skip-ready" if panel.submit_fast_skip_ready_checkbox.isChecked() else ""
                self.cards["submit_fast"].set_summary(
                    f"{panel.submit_fast_wait_input.value()} ms{suffix}",
                    tone="warning" if suffix else "running",
                )
            else:
                self.cards["submit_fast"].set_summary("Off")

        def update_logs_summary(self) -> None:
            filename = self.owner.run_event_log_path.text().strip()
            if filename in {"", "-"}:
                text = "Chưa có log" if self.owner.live_config.language == "vi" else "No logs yet"
            else:
                text = filename
            self.cards["logs_output"].set_summary(text)

        def update_next_action(self) -> None:
            owner = self.owner
            vi = owner.live_config.language == "vi"
            profile = owner.profile_state
            if profile.last_inspect_time == "never":
                text = "Tiếp theo: Kiểm tra profile" if vi else "Next: Inspect Profile"
                tone = "warning"
            elif not profile.is_validated:
                text = "Profile chưa sẵn sàng cho mua thật" if vi else "Profile is not ready for Execute BUY"
                tone = "warning"
            elif owner._last_monitor_passed:
                text = (
                    "Monitor-Test đã ổn. Hãy kiểm tra lại trước khi mua thật."
                    if vi
                    else "Monitor-Test passed. Review settings before Execute BUY."
                )
                tone = "success"
            else:
                text = "Sẵn sàng chạy thử không submit." if vi else "Ready for a non-submit Monitor-Test."
                tone = "running"
            self.next_action_label.setText(text)
            self.next_action_label.setToolTip(text)
            self.next_action_label.setProperty("state", tone)
            self.next_action_label.style().unpolish(self.next_action_label)
            self.next_action_label.style().polish(self.next_action_label)
            self.cards["quick_start"].set_summary(
                "Next step" if not vi else "Bước tiếp theo",
                tone=tone,
            )

        def show_execute_ack_attention(self, reason_code: str) -> None:
            control = self.owner.live_control_panel
            mapping = {
                "EXECUTE_ACK_NOT_CHECKED": (control.execute_ack_checkbox, self.execute_ack_row),
                "SUBMIT_FAST_ACK_NOT_CHECKED": (
                    control.submit_fast_skip_ack_checkbox,
                    self.submit_fast_ack_row,
                ),
            }
            selected = mapping.get(reason_code)
            for checkbox, row in (
                (control.execute_ack_checkbox, self.execute_ack_row),
                (control.submit_fast_skip_ack_checkbox, self.submit_fast_ack_row),
            ):
                attention = selected is not None and checkbox is selected[0]
                row.setProperty("attention", attention)
                row.style().unpolish(row)
                row.style().polish(row)
            if selected is None:
                self.execute_inline_warning.hide()
                return
            text = (
                "Vui lòng xác nhận mục này trước khi chạy mua thật."
                if self.owner.live_config.language == "vi"
                else "Confirm this acknowledgement before Execute BUY."
            )
            self.execute_inline_warning.setText(text)
            self.execute_inline_warning.show()
            selected[0].setFocus(Qt.FocusReason.OtherFocusReason)
            self.update_execute_safety_summary()

        def collapse_all(self) -> None:
            for card in self.cards.values():
                card.set_expanded(False)
            self.owner._remember_run_section_state("layout")

        def basic_layout(self) -> None:
            for key, card in self.cards.items():
                card.set_expanded(key in {"quick_start", "execute_safety", "buy_setup"})
            self.owner._remember_run_section_state("layout")

        def expand_all(self) -> None:
            for card in self.cards.values():
                card.set_expanded(True)
            self.owner._remember_run_section_state("layout")

        def reset_layout(self) -> None:
            for key, card in self.cards.items():
                card.set_expanded(DEFAULT_CARD_STATE[key])
            self.owner._remember_run_section_state("layout")

        def apply_state(self, state: dict[str, bool] | None) -> None:
            values = state or {}
            aliases = {
                "quick_start": ("quick_controls",),
                "buy_setup": ("basic_buy_setup",),
                "environment": ("live_safety", "safety_details"),
                "live_behavior": ("live_visibility",),
                "workflow_steps": ("live_buy_steps",),
                "recovery": ("timeout_recovery",),
                "command_details": ("command_preview",),
            }
            for key, card in self.cards.items():
                value = values.get(key)
                if value is None:
                    for alias in aliases.get(key, ()):
                        if alias in values:
                            value = values[alias]
                            break
                        if f"{alias}_expanded" in values:
                            value = values[f"{alias}_expanded"]
                            break
                card.set_expanded(DEFAULT_CARD_STATE[key] if value is None else bool(value))

        def state(self) -> dict[str, bool]:
            return {key: card.is_expanded for key, card in self.cards.items()}

        def reflow(self, width: int) -> None:
            if width < 360:
                self._mode = "ultra_compact"
                quick_columns = 1
                other_columns = 1
                stacked_forms = True
                stacked_values = True
                preset_columns = 1
            elif width < 520:
                self._mode = "compact"
                quick_columns = 2
                other_columns = 1
                stacked_forms = False
                stacked_values = False
                preset_columns = 2
            elif width < 760:
                self._mode = "comfortable"
                quick_columns = 3
                other_columns = 2
                stacked_forms = False
                stacked_values = False
                preset_columns = 3
            else:
                self._mode = "wide"
                quick_columns = 4
                other_columns = 3
                stacked_forms = False
                stacked_values = False
                preset_columns = 3

            self.quick_environment_grid.reflow(min(3, quick_columns))
            self.quick_run_grid.reflow(min(2, quick_columns))
            self.quick_process_grid.reflow(min(2, quick_columns))
            self.quick_window_grid.reflow(preset_columns)
            self.logs_grid.reflow(other_columns)
            for form in self._responsive_forms:
                form.reflow(stacked=stacked_forms, pairs_per_row=2 if width >= 760 else 1)
            for panel in self._key_value_panels:
                panel.reflow(stacked=stacked_values)
            self.page.setProperty("responsiveMode", self._mode)
            self.page.style().unpolish(self.page)
            self.page.style().polish(self.page)

        def retranslate(self, language: str) -> None:
            vietnamese = language == "vi"
            titles = (
                (
                    "Bắt đầu nhanh",
                    "Thiết lập BUY",
                    "Môi trường / Profile",
                    "Hành vi khi chạy live",
                    "An toàn mua thật",
                    "Trạng thái live",
                    "Các bước chạy BUY",
                    "Tốc độ & thời gian",
                    "Kiểm tra reset",
                    "Phục hồi",
                    "Submit nhanh",
                    "Log & đầu ra",
                    "Chi tiết lệnh",
                )
                if vietnamese
                else (
                    "Quick Start",
                    "BUY Setup",
                    "Environment / Profile",
                    "Live Run Behavior",
                    "Execute Safety",
                    "Live Status",
                    "BUY Workflow Steps",
                    "Timing & Speed",
                    "Reset Validation",
                    "Recovery",
                    "Submit-Fast",
                    "Logs & Output",
                    "Command Details",
                )
            )
            for key, title in zip(RUN_CARD_ORDER, titles):
                self.cards[key].set_title(title)

            quick_groups = (
                ("Môi trường", "Chạy", "Tiến trình")
                if vietnamese
                else ("Environment", "Run", "Process")
            )
            for label, text in zip(self.quick_group_labels, quick_groups):
                label.setText(text)
            for button in (
                self.owner.run_normalize_button,
                self.owner.run_inspect_button,
                self.owner.run_focus_game_button,
                self.owner.live_control_panel.monitor_button,
                self.owner.live_control_panel.execute_button,
                self.owner.live_control_panel.stop_live_button,
                self.owner.live_control_panel.emergency_stop_live_button,
            ):
                button.setAccessibleName(button.text())
            self.owner.live_control_panel.execute_ack_checkbox.setAccessibleName(
                self.owner.live_control_panel.execute_ack_label.text()
            )
            self.owner.live_control_panel.submit_fast_skip_ack_checkbox.setAccessibleName(
                self.owner.live_control_panel.submit_fast_skip_ack_label.text()
            )

            self.collapse_all_action.setText("Thu gọn tất cả" if vietnamese else "Collapse all")
            self.basic_layout_action.setText("Mở chế độ cơ bản" if vietnamese else "Basic layout")
            self.expand_all_action.setText("Mở tất cả" if vietnamese else "Expand all")
            self.reset_layout_action.setText(
                "Khôi phục bố cục mặc định" if vietnamese else "Reset layout"
            )
            self.layout_menu_button.setText("Bố cục ▾" if vietnamese else "Layout ▾")
            self.layout_menu_button.setAccessibleName("Bố cục" if vietnamese else "Layout")
            self.token_policy_button.setText(
                "Xem chính sách token" if vietnamese else "Show token policy"
            )
            environment_labels = (
                (
                    "Admin",
                    "Profile",
                    "Xác thực",
                    "Khớp",
                    "Đo được",
                    "OCR",
                    "Ngưỡng",
                    "Hotkey",
                )
                if vietnamese
                else (
                    "Admin",
                    "Profile",
                    "Validation",
                    "Match",
                    "Measured",
                    "OCR",
                    "Threshold",
                    "Hotkey",
                )
            )
            for index, text in enumerate(environment_labels):
                self.environment_panel.set_label(index, text)
            status_labels = (
                (
                    "Tiến trình",
                    "Workflow",
                    "Giá trước",
                    "Giá hiện tại",
                    "Sự kiện mới nhất",
                    "Lỗi gần nhất",
                    "Lý do dừng",
                    "Kết quả cuối",
                )
                if vietnamese
                else (
                    "Process",
                    "Workflow",
                    "Last price",
                    "Current price",
                    "Latest event",
                    "Last error",
                    "Stop reason",
                    "Final result",
                )
            )
            for index, text in enumerate(status_labels):
                self.status_key_values.set_label(index, text)
            output_labels = (
                ("Log sự kiện", "Log giá", "Kết quả JSON")
                if vietnamese
                else ("Event log", "Price log", "Result JSON")
            )
            for index, text in enumerate(output_labels):
                self.output_paths.set_label(index, text)
            if not self.owner.live_log_panel.current_command:
                self.owner.command_summary_label.setText(
                    "Chưa có lệnh được chuẩn bị."
                    if vietnamese
                    else "No command has been prepared."
                )
                self.owner.run_command_preview.setPlaceholderText(
                    "Chưa có lệnh được chuẩn bị."
                    if vietnamese
                    else "No command has been prepared."
                )
                self.cards["command_details"].set_summary(
                    "Chưa có lệnh" if vietnamese else "No command"
                )
            self.owner.live_control_panel.emergency_stop_live_button.setToolTip(
                "Alt+S hoạt động kể cả khi phần này đang thu gọn hoặc UI không được focus."
                if vietnamese
                else "Alt+S remains available even when this section is collapsed or the UI is not focused."
            )
            self.refresh_summaries()

        def update_environment(self) -> None:
            owner = self.owner
            profile = owner.profile_state
            vi = owner.live_config.language == "vi"
            unknown = "Chưa kiểm tra profile" if vi else "Profile not inspected"
            canonical = profile.canonical_physical_client
            measured = profile.physical_client
            short_profile = canonical if canonical != "unknown" else unknown
            if canonical == "1600x900":
                short_profile = "1600×900 Laptop"
            elif canonical == "1920x1080":
                short_profile = "1920×1080 External"
            match = profile.geometry_match_status
            if match == "not inspected":
                match = unknown
            values = self.environment_values
            values["admin"].setText("OK" if owner.admin_enabled else ("Bị chặn" if vi else "Blocked"))
            values["geometry"].setText(measured if measured != "unknown" else unknown)
            values["profile"].setText(short_profile)
            details = "\n".join(
                value for value in (profile.profile_id, profile.fixed_profile_path) if value
            )
            values["profile"].setToolTip(details)
            status_text = profile.status if profile.status != "unknown" else unknown
            if profile.is_validated:
                status_text = "Đã xác thực" if vi else "Validated"
            values["status"].setText(status_text)
            values["match"].setText(match)
            values["measured"].setText(measured if measured != "unknown" else unknown)
            values["canonical"].setText(canonical if canonical != "unknown" else unknown)
            values["delta"].setText(profile.measured_delta if profile.measured_delta != "unknown" else "-")
            values["tolerance"].setText(profile.profile_match_tolerance_px if profile.profile_match_tolerance_px != "unknown" else "-")
            values["ocr"].setText("Digit template")
            values["confidence"].setText(profile.ocr_threshold)
            values["hotkey"].setText(owner.live_config.emergency_stop_hotkey)
            summary = short_profile
            if profile.is_validated:
                summary += " · Validated"
            self.cards["environment"].set_summary(
                summary,
                tone="success" if profile.is_validated else "warning",
            )

        def update_live_status_summary(self) -> None:
            status = self.owner.live_status_panel
            raw_state = status.workflow_state_value.text() or "IDLE"
            vi = self.owner.live_config.language == "vi"
            friendly = {
                "IDLE": "Đang nghỉ" if vi else "Idle",
                "PROCESS_STARTING": "Đang khởi động" if vi else "Starting",
                "WAITING_FOR_GAME_FOREGROUND": "Đang chờ game" if vi else "Waiting for game",
                "MONITORING_STARTED": "Đang theo dõi giá" if vi else "Monitoring price",
                "MONITOR_ITERATION_STARTED": "Đang theo dõi giá" if vi else "Monitoring price",
                "RESET_DETECTED": "Đã phát hiện reset" if vi else "Reset detected",
                "BUY_CONFIRM_CLICKED": "Đã click xác nhận" if vi else "BUY confirm clicked",
                "STOPPED": "Đã dừng" if vi else "Stopped",
                "EMERGENCY_STOPPED": "Dừng khẩn cấp" if vi else "Emergency stopped",
            }.get(raw_state, raw_state.replace("_", " ").title())
            current = status.current_max_price_value.text()
            error = status.last_error_value.text()
            process = "Running" if self.owner.process_runner.is_running else "Idle"
            if vi:
                process = "Đang chạy" if self.owner.process_runner.is_running else "Đang nghỉ"
            presentation = self.live_status_values
            presentation["process"].setText(process)
            presentation["workflow"].setText(friendly)
            presentation["workflow"].setToolTip(raw_state)
            presentation["last_price"].setText(status.last_max_price_value.text())
            presentation["current_price"].setText(current)
            presentation["latest_event"].setText(friendly)
            presentation["latest_event"].setToolTip(raw_state)
            presentation["last_error"].setText(error)
            presentation["stop_reason"].setText(status.stop_reason_value.text())
            presentation["final_result"].setText(status.verification_result_value.text())
            if error not in {"", "-"}:
                summary = f"Lỗi · {error}" if vi else f"Error · {error}"
                tone = "danger"
            elif current not in {"", "-"}:
                summary = f"{friendly} · {current}"
                tone = "running" if self.owner.process_runner.is_running else "neutral"
            else:
                summary = friendly
                tone = "running" if self.owner.process_runner.is_running else "neutral"
            self.cards["live_status"].set_summary(summary, tone=tone)

        def update_workflow_steps(self) -> None:
            owner = self.owner
            vi = owner.live_config.language == "vi"
            smart_states = getattr(owner, "_smart_execute_step_states", {})
            normalized = "pass" in owner.window_normalized_badge.text().lower()
            inspected = owner.profile_state.last_inspect_time != "never"
            configured = owner.live_config_panel.favorite_row_input.value() >= 1
            monitor_passed = owner._last_monitor_passed
            execute_started = owner.current_process_kind == "execute"
            names = (
                ("Chuẩn hóa", "Kiểm tra profile", "Thiết lập dòng/giờ", "Chạy thử", "Mua thật")
                if vi
                else ("Normalize", "Inspect Profile", "Set row/time", "Monitor-Test", "Execute BUY")
            )
            if smart_states:
                keys = ("normalize", "inspect", "setup", "monitor", "execute")
                state_text = {
                    "pending": "Chờ" if vi else "Pending",
                    "running": "Đang chạy" if vi else "Running",
                    "complete": "Hoàn tất" if vi else "Complete",
                    "failed": "Lỗi" if vi else "Failed",
                    "blocked": "Bị chặn" if vi else "Blocked",
                    "cancelled": "Đã hủy" if vi else "Cancelled",
                    "stopped": "Đã dừng" if vi else "Stopped",
                    "warning": "Cảnh báo" if vi else "Warning",
                }
                tone_by_state = {
                    "complete": "complete",
                    "running": "recommended",
                    "warning": "recommended",
                    "failed": "failed",
                    "blocked": "failed",
                    "cancelled": "pending",
                    "stopped": "pending",
                }
                for index, (label, name, key) in enumerate(
                    zip(owner.live_buy_step_labels, names, keys)
                ):
                    state = str(smart_states.get(key, "pending"))
                    label.setText(f"{index + 1}. {name} — {state_text.get(state, state)}")
                    label.setProperty("state", tone_by_state.get(state, "pending"))
                    label.style().unpolish(label)
                    label.style().polish(label)
                runtime_stage = getattr(owner, "_runtime_stage", "IDLE")
                runtime_text = getattr(owner, "_runtime_visible_text", "")
                summary = runtime_text if runtime_stage != "IDLE" and runtime_text else getattr(owner, "_smart_execute_summary", "") or (
                    "Smart Execute" if not vi else "Mua thật thông minh"
                )
                self.cards["workflow_steps"].set_summary(
                    summary,
                    tone=(
                        "danger"
                        if any(smart_states.get(key) in {"failed", "blocked"} for key in keys)
                        else "running"
                        if any(smart_states.get(key) == "running" for key in keys)
                        else "success"
                    ),
                )
                return
            complete = (normalized, inspected, configured, monitor_passed, execute_started)
            try:
                recommended = complete.index(False)
            except ValueError:
                recommended = 4
            for index, (label, name, done) in enumerate(
                zip(owner.live_buy_step_labels, names, complete)
            ):
                if done:
                    prefix = "Hoàn tất" if vi else "Complete"
                    state = "complete"
                elif index == recommended:
                    prefix = "Tiếp theo" if vi else "Next"
                    state = "recommended"
                else:
                    prefix = "Chờ" if vi else "Pending"
                    state = "pending"
                label.setText(f"{index + 1}. {name} — {prefix}")
                label.setProperty("state", state)
                label.style().unpolish(label)
                label.style().polish(label)
            count = sum(complete)
            self.cards["workflow_steps"].set_summary(
                f"{count}/5",
                tone="success" if count == 5 else "running",
            )


else:

    class RunTabView:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create RunTabView.") from _PYSIDE_IMPORT_ERROR
