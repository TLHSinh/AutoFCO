from __future__ import annotations

from typing import Any

from fc_auto.ui.theme import UI_METRICS, theme_tokens
from fc_auto.ui.widgets.collapsible_card import CollapsibleCard
from fc_auto.ui.widgets.key_value_panel import KeyValuePanel
from fc_auto.ui.widgets.responsive_layout import FormItem, ResponsiveForm, ResponsiveGrid

try:  # pragma: no cover - desktop dependency availability varies.
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import (
        QCheckBox,
        QGridLayout,
        QHBoxLayout,
        QLabel,
        QMenu,
        QPushButton,
        QScrollArea,
        QSizePolicy,
        QTabWidget,
        QTextEdit,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    Qt = None
    QColor = object  # type: ignore[assignment]
    QCheckBox = object  # type: ignore[assignment]
    QGridLayout = object  # type: ignore[assignment]
    QHBoxLayout = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QMenu = object  # type: ignore[assignment]
    QPushButton = object  # type: ignore[assignment]
    QScrollArea = object  # type: ignore[assignment]
    QSizePolicy = object  # type: ignore[assignment]
    QTabWidget = object  # type: ignore[assignment]
    QTextEdit = object  # type: ignore[assignment]
    QToolButton = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    QWidget = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


RUN_CARD_ORDER = (
    "buy_setup",
    "quick_start",
    "execute_safety",
    "live_status",
    "workflow_steps",
    "advanced",
    "logs_output",
    "command_details",
)

NARROW_CARD_ORDER = (
    "quick_start",
    "buy_setup",
    "execute_safety",
    "live_status",
    "workflow_steps",
    "advanced",
    "logs_output",
    "command_details",
)

DEFAULT_CARD_STATE = {
    "buy_setup": True,
    "quick_start": True,
    "execute_safety": True,
    "live_status": True,
    "workflow_steps": False,
    "advanced": False,
    "logs_output": True,
    "command_details": False,
}


if PYSIDE_AVAILABLE:

    class RunTabView(QScrollArea):  # type: ignore[misc]
        """Responsive live BUY workspace backed by the existing UI controller."""

        def __init__(self, owner: Any) -> None:
            super().__init__()
            self.owner = owner
            self.cards: dict[str, CollapsibleCard] = {}
            self._mode = "compact"
            self._follow_log = True

            self.setWidgetResizable(True)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setFrameShape(QScrollArea.Shape.NoFrame)
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)

            self.page = QWidget()
            self.page.setObjectName("runWorkspace")
            self.page.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Maximum)
            self.layout_root = QVBoxLayout(self.page)
            self.layout_root.setContentsMargins(8, 8, 8, 10)
            self.layout_root.setSpacing(UI_METRICS.space_sm)

            self._build_header()
            self.workspace_grid = QGridLayout()
            self.workspace_grid.setContentsMargins(0, 0, 0, 0)
            self.workspace_grid.setHorizontalSpacing(UI_METRICS.space_sm)
            self.workspace_grid.setVerticalSpacing(UI_METRICS.space_sm)
            self.layout_root.addLayout(self.workspace_grid)
            self._build_cards()
            self._connect_summary_sources()
            self._configure_tab_order()
            self.layout_root.addStretch(1)
            self.setWidget(self.page)
            self.reflow(420)
            self.refresh_summaries()

        def _build_header(self) -> None:
            header = QWidget()
            header.setObjectName("runHeader")
            layout = QVBoxLayout(header)
            layout.setContentsMargins(4, 2, 4, 2)
            layout.setSpacing(5)

            title_row = QHBoxLayout()
            self.layout_menu_button = QToolButton()
            self.layout_menu_button.setObjectName("runLayoutMenuButton")
            self.layout_menu_button.setText("Layout ▾")
            self.layout_menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self.layout_menu_button.setAccessibleName("Run layout options")
            self.layout_menu = QMenu(self.layout_menu_button)
            self.collapse_all_action = self.layout_menu.addAction("Collapse all")
            self.basic_layout_action = self.layout_menu.addAction("Basic layout")
            self.expand_all_action = self.layout_menu.addAction("Expand all")
            self.reset_layout_action = self.layout_menu.addAction("Reset layout")
            self.layout_menu_button.setMenu(self.layout_menu)
            title_row.addWidget(self.layout_menu_button)

            self.page_title = QLabel("Live BUY Control")
            self.page_title.setObjectName("pageTitle")
            title_row.addWidget(self.page_title)
            title_row.addStretch(1)
            self.runtime_indicator_label = QLabel("Idle")
            self.runtime_indicator_label.setObjectName("runtimeIndicator")
            self.runtime_indicator_label.setProperty("state", "idle")
            self.runtime_indicator_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.runtime_indicator_label.setSizePolicy(
                QSizePolicy.Policy.Maximum,
                QSizePolicy.Policy.Fixed,
            )
            self.runtime_indicator_label.setAccessibleName("Run runtime indicator")
            title_row.addWidget(self.runtime_indicator_label)
            layout.addLayout(title_row)

            self.page_subtitle = QLabel(
                "Configure once, monitor clearly, submit through guarded CLI gates."
            )
            self.page_subtitle.setObjectName("pageSubtitle")
            self.page_subtitle.setWordWrap(True)
            layout.addWidget(self.page_subtitle)

            self.context_chips: dict[str, QLabel] = {}
            chips: list[QLabel] = []
            for key, text in (
                ("admin", "Admin —"),
                ("profile", "Profile not inspected"),
                ("process", "Idle"),
                ("hotkey", "Alt+S"),
            ):
                chip = QLabel(text)
                chip.setObjectName("workspaceChip")
                chip.setProperty("tone", "neutral")
                chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
                chip.setMinimumWidth(0)
                chip.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
                self.context_chips[key] = chip
                chips.append(chip)
            self.context_grid = ResponsiveGrid(chips)
            layout.addWidget(self.context_grid)
            # The application header already owns this global context. Keep the
            # bindings alive for existing status updates without repeating it.
            self.context_grid.hide()
            self.layout_root.addWidget(header)

            self.collapse_all_action.triggered.connect(self.collapse_all)
            self.basic_layout_action.triggered.connect(self.basic_layout)
            self.expand_all_action.triggered.connect(self.expand_all)
            self.reset_layout_action.triggered.connect(self.reset_layout)

        def _add_card(self, key: str, title: str, content: QWidget, summary: str = "") -> CollapsibleCard:
            card = CollapsibleCard(
                title,
                content,
                expanded=DEFAULT_CARD_STATE[key],
                summary=summary,
            )
            card.toggled.connect(
                lambda _checked, name=key: self.owner._remember_run_section_state(name)
            )
            self.cards[key] = card
            return card

        def _build_cards(self) -> None:
            self._build_buy_setup()
            self._build_quick_start()
            self._build_execute_safety()
            self._build_live_status()
            self._build_workflow_steps()
            self._build_advanced()
            self._build_logs_output()
            self._build_command_details()

        def _build_buy_setup(self) -> None:
            panel = self.owner.live_config_panel
            self.buy_form = ResponsiveForm(
                (
                    FormItem(panel.workflow_label, panel.workflow_combo),
                    FormItem(panel.favorite_row_label, panel.favorite_row_input),
                    FormItem(panel.reset_start_label, panel.reset_start_time),
                    FormItem(panel.reset_end_label, panel.reset_end_time),
                    FormItem(panel.success_quantity_label, panel.success_quantity_input),
                    FormItem(panel.speed_preset_label, panel.speed_preset_combo),
                )
            )
            for field in (
                panel.workflow_combo,
                panel.favorite_row_input,
                panel.reset_start_time,
                panel.reset_end_time,
                panel.success_quantity_input,
                panel.speed_preset_combo,
            ):
                field.setFixedHeight(UI_METRICS.control_height)
            panel.favorite_row_input.setMaximumWidth(86)
            panel.success_quantity_input.setMaximumWidth(100)
            panel.reset_start_time.setMaximumWidth(120)
            panel.reset_end_time.setMaximumWidth(120)
            panel.speed_preset_combo.setMaximumWidth(230)
            self.quick_window_grid = ResponsiveGrid(
                (
                    panel.next_10_minutes_button,
                    panel.next_20_minutes_button,
                    panel.current_minute_20_button,
                )
            )
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(7)
            layout.addWidget(self.buy_form)
            layout.addWidget(panel.speed_preset_hint)
            layout.addWidget(self.quick_window_grid)
            panel.reset_window_warning_label.setObjectName("statusBadge")
            panel.reset_window_warning_label.setSizePolicy(
                QSizePolicy.Policy.Maximum,
                QSizePolicy.Policy.Fixed,
            )
            layout.addWidget(panel.reset_window_warning_label)
            card = self._add_card("buy_setup", "BUY Configuration", content)
            self.owner.basic_buy_setup_section = card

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

            self.setup_grid = ResponsiveGrid(
                (owner.run_normalize_button, owner.run_inspect_button, owner.run_focus_game_button)
            )
            self.quick_grid = self.setup_grid
            self.run_grid = ResponsiveGrid(
                (owner.live_control_panel.monitor_button, owner.live_control_panel.execute_button)
            )
            self.process_grid = ResponsiveGrid(
                (owner.live_control_panel.stop_live_button, owner.live_control_panel.emergency_stop_live_button)
            )
            self.quick_group_labels = [QLabel() for _ in range(3)]
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(5)
            for label, grid in zip(
                self.quick_group_labels,
                (self.setup_grid, self.run_grid, self.process_grid),
            ):
                label.setObjectName("groupCaption")
                layout.addWidget(label)
                layout.addWidget(grid)
            self.next_action_label = QLabel()
            self.next_action_label.setObjectName("nextActionHelper")
            self.next_action_label.setWordWrap(True)
            self.next_action_label.setAccessibleName("Recommended next action")
            layout.addWidget(self.next_action_label)
            card = self._add_card("quick_start", "Run Control", content, "Ready")
            owner.quick_controls_section = card

        def _build_execute_safety(self) -> None:
            control = self.owner.live_control_panel
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(6)
            layout.addWidget(control.submit_token_status_label)
            control.submit_token_policy_label.hide()
            self.token_policy_button = QToolButton()
            self.token_policy_button.setCheckable(True)
            self.token_policy_button.toggled.connect(control.submit_token_policy_label.setVisible)
            layout.addWidget(self.token_policy_button)
            layout.addWidget(control.submit_token_policy_label)

            self.ack_state_labels: dict[QCheckBox, QLabel] = {}
            for checkbox, label in ((control.execute_ack_checkbox, control.execute_ack_label),):
                row_widget = QWidget()
                row_widget.setObjectName("acknowledgementRow")
                row = QHBoxLayout(row_widget)
                row.setContentsMargins(6, 4, 6, 4)
                row.setSpacing(8)
                checkbox.setMinimumSize(28, 28)
                checkbox.setAccessibleName(label.text())
                checkbox.setAccessibleDescription(
                    "Required acknowledgement for the guarded Execute preflight."
                )
                label.setWordWrap(True)
                label.setBuddy(checkbox)
                row.addWidget(checkbox, 0, Qt.AlignmentFlag.AlignTop)
                row.addWidget(label, 1)
                state = QLabel()
                state.setObjectName("inlineStateBadge")
                self.ack_state_labels[checkbox] = state
                row.addWidget(state, 0, Qt.AlignmentFlag.AlignTop)
                layout.addWidget(row_widget)
                self.execute_ack_row = row_widget
                self.submit_fast_ack_row = row_widget
            self.execute_inline_warning = QLabel()
            self.execute_inline_warning.setObjectName("executeInlineWarning")
            self.execute_inline_warning.setWordWrap(True)
            self.execute_inline_warning.hide()
            layout.addWidget(self.execute_inline_warning)
            card = self._add_card("execute_safety", "Execute Safety", content, "1 check")
            self.owner.execute_safety_section = card
            self.owner.execute_ack_container = content

        def _build_live_status(self) -> None:
            owner = self.owner
            self.live_status_values = {
                key: QLabel("-")
                for key in (
                    "process", "workflow", "last_price", "current_price",
                    "latest_event", "last_error", "stop_reason", "final_result",
                )
            }
            self.environment_values = {
                key: QLabel("-")
                for key in ("admin", "profile", "status", "match", "measured", "ocr", "confidence", "hotkey")
            }
            self.status_key_values = KeyValuePanel(
                tuple((label, self.live_status_values[key]) for label, key in (
                    ("Process", "process"), ("Current step", "workflow"),
                    ("Previous price", "last_price"), ("Current price", "current_price"),
                    ("Latest event", "latest_event"), ("Last error", "last_error"),
                    ("Stop reason", "stop_reason"), ("Final result", "final_result"),
                ))
            )
            self.environment_panel = KeyValuePanel(
                tuple((label, self.environment_values[key]) for label, key in (
                    ("Administrator", "admin"), ("Profile", "profile"),
                    ("Profile state", "status"), ("Window match", "match"),
                    ("Measured client", "measured"), ("Price reader", "ocr"),
                    ("OCR threshold", "confidence"), ("Emergency Stop", "hotkey"),
                ))
            )
            self.status_tabs = QTabWidget()
            self.status_tabs.setObjectName("statusTabs")
            self.status_tabs.setDocumentMode(True)
            self.status_tabs.addTab(self.status_key_values, "Live")
            self.status_tabs.addTab(self.environment_panel, "Environment")
            card = self._add_card("live_status", "Status", self.status_tabs, "Idle")
            owner.live_status_section = card
            owner.admin_banner = QLabel()
            owner.admin_banner.setWordWrap(True)
            owner.admin_banner.setObjectName("adminWarningBanner")
            owner.run_restart_admin_button = QPushButton()
            self.environment_panel.layout().addWidget(owner.admin_banner)
            self.environment_panel.layout().addWidget(owner.run_restart_admin_button)
            owner.admin_status_badge = self.environment_values["admin"]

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
                layout.addWidget(label)
            owner.current_mode_badge = QLabel("Monitor-Test / Execute BUY")
            owner.window_normalized_badge = QLabel("-")
            owner.geometry_inspected_badge = QLabel("-")
            owner.ocr_benchmark_badge = QLabel("-")
            owner.profile_validated_badge = QLabel("-")
            owner.monitor_result_badge = QLabel("-")
            owner.execute_armed_badge = QLabel("-")
            card = self._add_card("workflow_steps", "Workflow Progress", content, "0/5")
            owner.live_buy_steps_section = card

        def _build_advanced(self) -> None:
            owner = self.owner
            panel = owner.live_config_panel
            live_content = QWidget()
            live_layout = QVBoxLayout(live_content)
            live_layout.setContentsMargins(8, 8, 8, 8)
            owner.live_visibility_label = QLabel("Live UI")
            owner.countdown_seconds_label = QLabel("Countdown seconds")
            self.live_behavior_form = ResponsiveForm(
                (
                    FormItem(owner.live_visibility_label, owner.live_visibility_combo),
                    FormItem(owner.countdown_seconds_label, owner.countdown_seconds_input),
                )
            )
            live_layout.addWidget(self.live_behavior_form)
            for widget in (
                owner.remember_visibility_checkbox, owner.focus_game_checkbox,
                owner.countdown_checkbox, owner.restore_ui_checkbox, owner.require_admin_checkbox,
            ):
                live_layout.addWidget(widget)
            owner.minimize_ui_checkbox.hide()
            owner.keep_visible_warning_label = QLabel()
            owner.keep_visible_warning_label.setObjectName("inlineWarningLabel")
            owner.keep_visible_warning_label.setWordWrap(True)
            live_layout.addWidget(owner.keep_visible_warning_label)

            self.advanced_tabs = QTabWidget()
            self.advanced_tabs.setDocumentMode(True)
            self.advanced_tabs.addTab(live_content, "Live behavior")
            self.advanced_tabs.addTab(panel.timing_section.content, "Timing")
            self.advanced_tabs.addTab(panel.reset_validation_section.content, "Reset")
            self.advanced_tabs.addTab(panel.timeout_recovery_section.content, "Recovery")
            self.advanced_tabs.addTab(panel.submit_fast_section.content, "Submit Fast")
            card = self._add_card("advanced", "Advanced Options", self.advanced_tabs, "Safe defaults")
            owner.live_visibility_section = card

        def _build_logs_output(self) -> None:
            owner = self.owner
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(6)
            toolbar = QHBoxLayout()
            self.follow_log_checkbox = QCheckBox("Follow latest")
            self.follow_log_checkbox.setChecked(True)
            self.clear_run_log_button = QPushButton("Clear")
            self.clear_run_log_button.setObjectName("secondaryButton")
            toolbar.addWidget(self.follow_log_checkbox)
            toolbar.addStretch(1)
            toolbar.addWidget(self.clear_run_log_button)
            layout.addLayout(toolbar)
            self.run_console = QTextEdit()
            self.run_console.setObjectName("runLogConsole")
            self.run_console.setReadOnly(True)
            self.run_console.setAcceptRichText(False)
            self.run_console.setMinimumWidth(0)
            self.run_console.setMinimumHeight(150)
            self.run_console.document().setMaximumBlockCount(4000)
            self.run_console.setAccessibleName("Live workflow log")
            layout.addWidget(self.run_console)

            owner.run_event_log_path = QLabel("-")
            owner.run_price_log_path = QLabel("-")
            owner.run_result_json_path = QLabel("-")
            self.output_paths = KeyValuePanel((
                ("Event log", owner.run_event_log_path),
                ("Price log", owner.run_price_log_path),
                ("Result JSON", owner.run_result_json_path),
            ))
            layout.addWidget(self.output_paths)
            owner.run_copy_command_button = QPushButton()
            owner.run_open_logs_button = QPushButton()
            owner.run_open_diagnostics_button = QPushButton()
            self.logs_grid = ResponsiveGrid((
                owner.run_copy_command_button,
                owner.run_open_logs_button,
                owner.run_open_diagnostics_button,
            ))
            layout.addWidget(self.logs_grid)
            self.follow_log_checkbox.toggled.connect(self._set_follow_log)
            self.clear_run_log_button.clicked.connect(self.run_console.clear)
            card = self._add_card("logs_output", "Live Progress & Log", content, "No logs yet")
            owner.logs_output_section = card

        def _build_command_details(self) -> None:
            owner = self.owner
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            owner.run_safety_label = QLabel("BUY SUBMIT BLOCKED")
            owner.run_safety_label.setObjectName("runSafetyLabel")
            owner.command_summary_label = QLabel("No command prepared.")
            owner.command_summary_label.setWordWrap(True)
            owner.run_show_full_command_button = QPushButton("Show full command")
            owner.run_show_full_command_button.setCheckable(True)
            owner.run_command_preview = QTextEdit()
            owner.run_command_preview.setReadOnly(True)
            owner.run_command_preview.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
            owner.run_command_preview.setMinimumWidth(0)
            owner.run_command_preview.setMinimumHeight(60)
            owner.run_command_preview.hide()
            owner.run_show_full_command_button.toggled.connect(owner.run_command_preview.setVisible)
            layout.addWidget(owner.run_safety_label)
            layout.addWidget(owner.command_summary_label)
            layout.addWidget(owner.run_show_full_command_button)
            layout.addWidget(owner.run_command_preview)
            card = self._add_card("command_details", "Command Details", content, "No command")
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
                panel.submit_fast_wait_input.valueChanged,
                panel.speed_preset_combo.currentIndexChanged,
                panel.adaptive_pacing_checkbox.toggled,
                panel.submit_fast_path_checkbox.toggled,
                panel.submit_fast_skip_ready_checkbox.toggled,
                control.execute_ack_checkbox.toggled,
                self.owner.live_visibility_combo.currentIndexChanged,
            ):
                signal.connect(lambda *_args: self.refresh_summaries())

        def _configure_tab_order(self) -> None:
            owner = self.owner
            controls = (
                owner.live_config_panel.favorite_row_input,
                owner.live_config_panel.workflow_combo,
                owner.live_config_panel.reset_start_time,
                owner.live_config_panel.reset_end_time,
                owner.live_config_panel.success_quantity_input,
                owner.live_config_panel.speed_preset_combo,
                owner.run_normalize_button,
                owner.run_inspect_button,
                owner.run_focus_game_button,
                owner.live_control_panel.monitor_button,
                owner.live_control_panel.execute_button,
                owner.live_control_panel.execute_ack_checkbox,
                owner.live_control_panel.stop_live_button,
                owner.live_control_panel.emergency_stop_live_button,
            )
            for first, second in zip(controls, controls[1:]):
                QWidget.setTabOrder(first, second)

        def update_runtime_indicator(self, text: str, tooltip: str, state: str) -> None:
            self.runtime_indicator_label.setText(text)
            self.runtime_indicator_label.setToolTip(tooltip)
            self.runtime_indicator_label.setAccessibleDescription(tooltip)
            self.runtime_indicator_label.setProperty("state", state)
            self.runtime_indicator_label.style().unpolish(self.runtime_indicator_label)
            self.runtime_indicator_label.style().polish(self.runtime_indicator_label)
            self.context_chips["process"].setText(text)
            self._polish_chip(self.context_chips["process"], state)

        def append_stream(self, text: str, channel: str = "stdout") -> None:
            if not text:
                return
            bar = self.run_console.verticalScrollBar()
            at_bottom = bar.value() >= bar.maximum() - 2
            tokens = theme_tokens(self.owner.live_config.theme)
            upper = text.upper()
            if channel == "stderr" or any(word in upper for word in ("ERROR", "FAILED", "ABORTED", "BLOCKED", "TRACEBACK")):
                color = tokens.danger
            elif any(word in upper for word in ("WARNING", "TIMEOUT", "LOW_CONFIDENCE")):
                color = tokens.warning
            elif any(word in upper for word in ("SUCCESS", "COMPLETED", " PASSED", "BUY_SUCCESS")):
                color = tokens.success
            else:
                color = tokens.text_primary
            self.run_console.setTextColor(QColor(color))
            self.run_console.insertPlainText(text)
            self.run_console.setTextColor(self.run_console.palette().text().color())
            if self._follow_log and at_bottom:
                bar.setValue(bar.maximum())
            self.cards["logs_output"].set_summary("Live", tone="running")

        def _set_follow_log(self, enabled: bool) -> None:
            self._follow_log = enabled
            if enabled:
                bar = self.run_console.verticalScrollBar()
                bar.setValue(bar.maximum())

        def refresh_summaries(self) -> None:
            self.update_buy_setup_summary()
            self.update_environment()
            self.update_execute_safety_summary()
            self.update_live_status_summary()
            self.update_workflow_steps()
            self.update_advanced_summary()
            self.update_logs_summary()
            self.update_next_action()

        def update_buy_setup_summary(self) -> None:
            panel = self.owner.live_config_panel
            workflow = str(panel.workflow_combo.currentData() or "buy").upper()
            summary = (
                f"{workflow} · {self._speed_short_label()} · Row {panel.favorite_row_input.value()} · "
                f"{panel.reset_start_time.time().toString('HH:mm')}–"
                f"{panel.reset_end_time.time().toString('HH:mm')}"
            )
            state = panel.reset_window_warning_label.property("class")
            tone = "danger" if state == "chipDanger" else "warning" if state == "chipWarning" else "success"
            self.cards["buy_setup"].set_summary(summary, tone=tone)

        def _speed_short_label(self) -> str:
            preset_id = str(self.owner.live_config_panel.speed_preset_combo.currentData() or "custom")
            return {
                "speed_1": "Speed 1",
                "speed_2": "Speed 2",
                "speed_3": "Speed 3",
                "custom": "Custom" if self.owner.live_config.language == "en" else "Tùy chỉnh",
            }.get(preset_id, "Speed")

        def update_execute_safety_summary(self) -> None:
            control = self.owner.live_control_panel
            missing = int(not control.execute_ack_checkbox.isChecked())
            vi = self.owner.live_config.language == "vi"
            if missing:
                text = f"Thiếu {missing} xác nhận" if vi else f"{missing} acknowledgement(s) missing"
                self.cards["execute_safety"].set_summary(text, tone="warning")
            else:
                self.cards["execute_safety"].set_summary("Sẵn sàng" if vi else "Ready", tone="success")
            for checkbox, label in self.ack_state_labels.items():
                checked = checkbox.isChecked()
                label.setText(("Đã xác nhận" if checked else "Chưa xác nhận") if vi else ("Confirmed" if checked else "Not confirmed"))
                label.setProperty("state", "success" if checked else "warning")
                label.style().unpolish(label)
                label.style().polish(label)

        def update_advanced_summary(self) -> None:
            panel = self.owner.live_config_panel
            fast = f" · Fast {panel.submit_fast_wait_input.value()} ms" if panel.submit_fast_path_checkbox.isChecked() else ""
            self.cards["advanced"].set_summary(
                f"{self.owner.live_visibility_combo.currentText()} · Open {panel.after_open_input.value()} ms{fast}"
            )

        def update_logs_summary(self) -> None:
            filename = self.owner.run_event_log_path.text().strip()
            if self.run_console.toPlainText().strip():
                self.cards["logs_output"].set_summary("Live", tone="running")
            else:
                text = filename if filename not in {"", "-"} else ("Chưa có log" if self.owner.live_config.language == "vi" else "No logs yet")
                self.cards["logs_output"].set_summary(text)

        def update_next_action(self) -> None:
            owner = self.owner
            vi = owner.live_config.language == "vi"
            workflow = owner.live_config.workflow.upper()
            action_vi = "bán" if owner.live_config.workflow == "sell" else "mua"
            if owner.profile_state.last_inspect_time == "never":
                text, tone = ("Tiếp theo: Kiểm tra profile" if vi else "Next: Inspect Profile"), "warning"
            elif not owner.profile_state.is_validated:
                text, tone = (
                    f"Profile chưa sẵn sàng để {action_vi} thật"
                    if vi
                    else f"Profile is not ready for Execute {workflow}"
                ), "warning"
            elif owner._last_monitor_passed:
                text, tone = (
                    f"Chạy thử đã ổn. Hãy kiểm tra lại trước khi {action_vi} thật."
                    if vi
                    else f"Monitor-Test passed. Review settings before Execute {workflow}."
                ), "success"
            else:
                text, tone = ("Sẵn sàng chạy thử không submit." if vi else "Ready for a non-submit Monitor-Test."), "running"
            self.next_action_label.setText(text)
            self.next_action_label.setToolTip(text)
            self.next_action_label.setProperty("state", tone)
            self.next_action_label.style().unpolish(self.next_action_label)
            self.next_action_label.style().polish(self.next_action_label)
            self.cards["quick_start"].set_summary("Bước tiếp theo" if vi else "Next step", tone=tone)

        def update_environment(self) -> None:
            owner = self.owner
            profile = owner.profile_state
            vi = owner.live_config.language == "vi"
            not_inspected = "Chưa kiểm tra profile" if vi else "Profile not inspected"
            canonical = profile.canonical_physical_client
            measured = profile.physical_client
            if canonical == "1600x900":
                friendly = "1600×900 Laptop"
            elif canonical == "1920x1080":
                friendly = "1920×1080 External"
            else:
                friendly = canonical if canonical not in {"", "unknown"} else not_inspected
            values = self.environment_values
            values["admin"].setText("OK" if owner.admin_enabled else ("Bị chặn" if vi else "Blocked"))
            values["profile"].setText(friendly)
            values["profile"].setToolTip("\n".join(v for v in (profile.profile_id, profile.fixed_profile_path) if v))
            inspected = (
                profile.last_inspect_time != "never"
                or (
                    profile.profile_id not in {"", "unknown"}
                    and profile.geometry_match_status not in {"", "not inspected"}
                )
            )
            values["status"].setText(
                ("Đã xác thực" if vi else "Validated")
                if profile.is_validated
                else ("Chưa xác thực" if vi else "Not validated")
                if inspected
                else not_inspected
            )
            if not inspected:
                match = not_inspected
            elif profile.geometry_match_status == "Tolerance / Dung sai":
                delta = profile.measured_delta if profile.measured_delta not in {"", "unknown"} else ""
                match = f"{'Dung sai' if vi else 'Tolerance'} {delta}".strip()
            else:
                match = "Chính xác" if vi else "Exact"
            values["match"].setText(match)
            values["match"].setToolTip(profile.profile_match_warning or match)
            if measured not in {"", "unknown"} and canonical not in {"", "unknown"}:
                values["measured"].setText(f"{measured} · {'chuẩn' if vi else 'canonical'} {canonical}")
            else:
                values["measured"].setText(not_inspected)
            values["ocr"].setText("Mẫu chữ số" if vi else "Digit template")
            values["confidence"].setText(profile.ocr_threshold)
            values["hotkey"].setText(owner.live_config.emergency_stop_hotkey)
            self._set_value_tone(values["admin"], "success" if owner.admin_enabled else "danger")
            self._set_value_tone(values["profile"], "success" if profile.is_validated else "warning" if inspected else "neutral")
            self._set_value_tone(values["status"], "success" if profile.is_validated else "warning" if inspected else "neutral")
            self._set_value_tone(values["match"], "warning" if profile.geometry_match_status == "Tolerance / Dung sai" else "success" if inspected else "neutral")

            self.context_chips["admin"].setText("Admin OK" if owner.admin_enabled else "Admin required")
            self._polish_chip(self.context_chips["admin"], "success" if owner.admin_enabled else "danger")
            self.context_chips["profile"].setText(friendly)
            self.context_chips["profile"].setToolTip(values["profile"].toolTip())
            self._polish_chip(self.context_chips["profile"], "success" if profile.is_validated else "warning")
            self.context_chips["hotkey"].setText(owner.live_config.emergency_stop_hotkey)
            if hasattr(owner, "app_header"):
                owner.app_header.update_context(
                    admin_ok=owner.admin_enabled,
                    profile=friendly,
                    profile_validated=profile.is_validated,
                    hotkey=owner.live_config.emergency_stop_hotkey,
                )

        def _polish_chip(self, chip: QLabel, tone: str) -> None:
            chip.setProperty("tone", tone)
            chip.style().unpolish(chip)
            chip.style().polish(chip)

        @staticmethod
        def _set_value_tone(value: QLabel, tone: str) -> None:
            value.setProperty("statusTone", tone)
            value.style().unpolish(value)
            value.style().polish(value)

        def update_live_status_summary(self) -> None:
            status = self.owner.live_status_panel
            raw = status.workflow_state_value.text() or "IDLE"
            vi = self.owner.live_config.language == "vi"
            friendly = {
                "IDLE": "Sẵn sàng" if vi else "Idle",
                "PROCESS_STARTING": "Đang khởi động" if vi else "Starting",
                "WAITING_FOR_GAME_FOREGROUND": "Đang chờ game" if vi else "Waiting for game",
                "MONITORING_STARTED": "Đang theo dõi giá" if vi else "Monitoring price",
                "MONITOR_ITERATION_STARTED": "Đang theo dõi giá" if vi else "Monitoring price",
                "RESET_DETECTED": "Đã phát hiện reset" if vi else "Reset detected",
                "BUY_CONFIRM_CLICKED": "Đã click xác nhận" if vi else "BUY confirm clicked",
                "SELL_CONFIRM_CLICKED": "Đã click xác nhận" if vi else "SELL confirm clicked",
                "SUCCESS": "Hoàn tất thành công" if vi else "Completed successfully",
                "COMPLETED": "Hoàn tất" if vi else "Completed",
                "SUBMITTED_NOT_VERIFIED": "Đã submit, chưa xác minh" if vi else "Submitted, not verified",
                "VERIFICATION_FAILED": "Xác minh thất bại" if vi else "Verification failed",
                "ERROR": "Lỗi workflow" if vi else "Workflow error",
                "ABORTED": "Đã dừng an toàn" if vi else "Safely aborted",
                "NOT_READY": "Chưa sẵn sàng" if vi else "Not ready",
                "STOPPED": "Đã dừng" if vi else "Stopped",
                "EMERGENCY_STOPPED": "Dừng khẩn cấp" if vi else "Emergency stopped",
            }.get(raw, "Đang xử lý workflow" if vi else "Workflow in progress")
            running = self.owner.process_runner.is_running
            values = self.live_status_values
            values["process"].setText(("Đang chạy" if vi else "Running") if running else ("Chưa chạy" if vi else "Not running"))
            values["workflow"].setText(friendly)
            values["workflow"].setToolTip(raw)
            values["last_price"].setText(status.last_max_price_value.text())
            values["current_price"].setText(status.current_max_price_value.text())
            values["latest_event"].setText(friendly)
            values["latest_event"].setToolTip(raw)
            values["last_error"].setText(status.last_error_value.text())
            values["stop_reason"].setText(status.stop_reason_value.text())
            values["final_result"].setText(status.verification_result_value.text())
            error = status.last_error_value.text()
            current = status.current_max_price_value.text()
            self._set_value_tone(values["process"], "running" if running else "neutral")
            self._set_value_tone(values["workflow"], "running" if running else "neutral")
            self._set_value_tone(values["current_price"], "running" if current not in {"", "-"} else "neutral")
            self._set_value_tone(values["last_error"], "danger" if error not in {"", "-"} else "neutral")
            if error not in {"", "-"}:
                summary, tone = (f"Lỗi · {error}" if vi else f"Error · {error}"), "danger"
            elif running:
                summary, tone = f"{friendly} · {current}", "running"
            elif raw in {"SUCCESS", "COMPLETED"}:
                summary, tone = friendly, "success"
            elif current not in {"", "-"}:
                summary, tone = f"{friendly} · {current}", "running" if running else "neutral"
            else:
                summary, tone = friendly, "running" if running else "neutral"
            self.cards["live_status"].set_summary(summary, tone=tone)

        def update_workflow_steps(self) -> None:
            owner = self.owner
            vi = owner.live_config.language == "vi"
            workflow = owner.live_config.workflow.upper()
            states = getattr(owner, "_smart_execute_step_states", {})
            action = "Bán thật" if owner.live_config.workflow == "sell" else "Mua thật"
            names = (
                ("Chuẩn hóa", "Kiểm tra profile", "Thiết lập dòng/giờ", "Chạy thử", action)
                if vi
                else ("Normalize", "Inspect Profile", "Set row/time", "Monitor-Test", f"Execute {workflow}")
            )
            if states:
                keys = ("normalize", "inspect", "setup", "monitor", "execute")
                words = {
                    "pending": "Chờ" if vi else "Pending", "running": "Đang chạy" if vi else "Running",
                    "complete": "Hoàn tất" if vi else "Complete", "failed": "Lỗi" if vi else "Failed",
                    "blocked": "Bị chặn" if vi else "Blocked", "cancelled": "Đã hủy" if vi else "Cancelled",
                    "stopped": "Đã dừng" if vi else "Stopped", "warning": "Cảnh báo" if vi else "Warning",
                }
                for index, (label, name, key) in enumerate(zip(owner.live_buy_step_labels, names, keys)):
                    state = str(states.get(key, "pending"))
                    label.setText(f"{index + 1}. {name} — {words.get(state, state)}")
                    tone = "complete" if state == "complete" else "failed" if state in {"failed", "blocked"} else "recommended" if state in {"running", "warning"} else "pending"
                    label.setProperty("state", tone)
                    label.style().unpolish(label)
                    label.style().polish(label)
                summary = getattr(owner, "_runtime_visible_text", "") or getattr(owner, "_smart_execute_summary", "") or "Smart Execute"
                tone = "danger" if any(states.get(k) in {"failed", "blocked"} for k in keys) else "running" if any(states.get(k) == "running" for k in keys) else "success"
                self.cards["workflow_steps"].set_summary(summary, tone=tone)
                return
            completed = (
                "pass" in owner.window_normalized_badge.text().lower(),
                owner.profile_state.last_inspect_time != "never",
                owner.live_config_panel.favorite_row_input.value() >= 1,
                owner._last_monitor_passed,
                owner.current_process_kind == "execute",
            )
            recommended = next((i for i, done in enumerate(completed) if not done), 4)
            for index, (label, name, done) in enumerate(zip(owner.live_buy_step_labels, names, completed)):
                word = ("Hoàn tất" if vi else "Complete") if done else ("Tiếp theo" if vi else "Next") if index == recommended else ("Chờ" if vi else "Pending")
                label.setText(f"{index + 1}. {name} — {word}")
                label.setProperty("state", "complete" if done else "recommended" if index == recommended else "pending")
                label.style().unpolish(label)
                label.style().polish(label)
            self.cards["workflow_steps"].set_summary(f"{sum(completed)}/5", tone="success" if all(completed) else "running")

        def show_execute_ack_attention(self, reason_code: str) -> None:
            control = self.owner.live_control_panel
            mapping = {
                "EXECUTE_ACK_NOT_CHECKED": (control.execute_ack_checkbox, self.execute_ack_row),
                "SUBMIT_FAST_ACK_NOT_CHECKED": (control.execute_ack_checkbox, self.execute_ack_row),
            }
            selected = mapping.get(reason_code)
            self.execute_ack_row.setProperty("attention", selected is not None)
            self.execute_ack_row.style().unpolish(self.execute_ack_row)
            self.execute_ack_row.style().polish(self.execute_ack_row)
            if selected is None:
                self.execute_inline_warning.hide()
                return
            vi = self.owner.live_config.language == "vi"
            workflow = self.owner.live_config.workflow.upper()
            action_vi = "bán" if self.owner.live_config.workflow == "sell" else "mua"
            self.execute_inline_warning.setText(
                f"Vui lòng xác nhận mục này trước khi chạy {action_vi} thật."
                if vi
                else f"Confirm this acknowledgement before Execute {workflow}."
            )
            self.execute_inline_warning.show()
            selected[0].setFocus(Qt.FocusReason.OtherFocusReason)
            self.update_execute_safety_summary()

        def collapse_all(self) -> None:
            for card in self.cards.values():
                card.set_expanded(False)
            self.owner._remember_run_section_state("layout")

        def basic_layout(self) -> None:
            for key, card in self.cards.items():
                card.set_expanded(DEFAULT_CARD_STATE[key])
            self.owner._remember_run_section_state("layout")

        def expand_all(self) -> None:
            for card in self.cards.values():
                card.set_expanded(True)
            self.owner._remember_run_section_state("layout")

        def reset_layout(self) -> None:
            self.basic_layout()

        def apply_state(self, state: dict[str, bool] | None) -> None:
            values = state or {}
            aliases = {
                "quick_start": ("quick_controls",), "buy_setup": ("basic_buy_setup",),
                "live_status": ("environment", "live_safety", "safety_details"),
                "workflow_steps": ("live_buy_steps",),
                "advanced": ("live_behavior", "timing", "reset_validation", "recovery", "submit_fast"),
                "command_details": ("command_preview",),
            }
            for key, card in self.cards.items():
                value = values.get(key)
                if value is None:
                    value = next((values[a] for a in aliases.get(key, ()) if a in values), None)
                card.set_expanded(DEFAULT_CARD_STATE[key] if value is None else bool(value))

        def state(self) -> dict[str, bool]:
            return {key: card.is_expanded for key, card in self.cards.items()}

        def _clear_workspace_grid(self) -> None:
            while self.workspace_grid.count():
                item = self.workspace_grid.takeAt(0)
                if item.widget() is not None:
                    item.widget().setParent(self.page)

        def reflow(self, width: int) -> None:
            self._clear_workspace_grid()
            self._mode = "ultra_compact" if width < 360 else "compact" if width < 520 else "comfortable" if width < 760 else "wide"
            if width < 760:
                for row, key in enumerate(NARROW_CARD_ORDER):
                    self.workspace_grid.addWidget(self.cards[key], row, 0)
                self.workspace_grid.setColumnStretch(0, 1)
            else:
                placements = {
                    "buy_setup": (0, 0), "quick_start": (0, 1),
                    "live_status": (1, 0), "execute_safety": (1, 1),
                    "workflow_steps": (2, 0), "advanced": (2, 1),
                    "logs_output": (3, 0, 1, 2), "command_details": (4, 0, 1, 2),
                }
                for key, placement in placements.items():
                    self.workspace_grid.addWidget(self.cards[key], *placement)
                self.workspace_grid.setColumnStretch(0, 1)
                self.workspace_grid.setColumnStretch(1, 1)
            self.setup_grid.reflow(2 if width < 520 else 3)
            self.run_grid.reflow(2)
            self.process_grid.reflow(2)
            self.quick_window_grid.reflow(2 if width < 520 else 3)
            self.logs_grid.reflow(1 if width < 420 else 2 if width < 760 else 3)
            self.buy_form.reflow(stacked=width < 280, pairs_per_row=2 if width >= 520 else 1)
            self.live_behavior_form.reflow(stacked=width < 520)
            self.status_key_values.reflow(stacked=width < 520)
            self.environment_panel.reflow(stacked=width < 520)
            self.output_paths.reflow(stacked=width < 520)
            self.page_subtitle.setVisible(width >= 520)
            self.run_console.setMinimumHeight(120 if width < 520 else 180)
            self._update_responsive_header(width)

        def resizeEvent(self, event: Any) -> None:
            super().resizeEvent(event)
            viewport_width = self.viewport().width()
            if viewport_width > 0:
                self.reflow(viewport_width)

        def _update_responsive_header(self, width: int) -> None:
            vi = self.owner.live_config.language == "vi"
            workflow = self.owner.live_config.workflow.upper()
            self.page_title.setVisible(width >= 360)
            if width < 420:
                self.page_title.setText(
                    f"Điều khiển {workflow}" if vi else f"{workflow} Control"
                )
                self.layout_menu_button.setText("Bố cục" if vi else "Layout")
            else:
                self.page_title.setText(
                    f"Điều khiển {workflow} trực tiếp"
                    if vi
                    else f"Live {workflow} Control"
                )
                self.layout_menu_button.setText("Bố cục ▾" if vi else "Layout ▾")

        def retranslate(self, language: str) -> None:
            vi = language == "vi"
            workflow = self.owner.live_config.workflow.upper()
            self.page_title.setText(
                f"Điều khiển {workflow} trực tiếp" if vi else f"Live {workflow} Control"
            )
            self.page_subtitle.setText("Cấu hình một lần, theo dõi rõ ràng, submit qua các cổng an toàn của CLI." if vi else "Configure once, monitor clearly, submit through guarded CLI gates.")
            titles = (
                f"Cấu hình {workflow}", "Điều khiển chạy", "An toàn Execute", "Trạng thái",
                "Tiến trình workflow", "Tùy chọn nâng cao", "Tiến trình & log trực tiếp", "Chi tiết lệnh",
            ) if vi else (
                f"{workflow} Configuration", "Run Control", "Execute Safety", "Status",
                "Workflow Progress", "Advanced Options", "Live Progress & Log", "Command Details",
            )
            for key, title in zip(RUN_CARD_ORDER, titles):
                self.cards[key].set_title(title)
            for label, text in zip(self.quick_group_labels, ("Môi trường", "Chạy", "Tiến trình") if vi else ("Environment", "Run", "Process")):
                label.setText(text)
            self.layout_menu_button.setText("Bố cục ▾" if vi else "Layout ▾")
            self.collapse_all_action.setText("Thu gọn tất cả" if vi else "Collapse all")
            self.basic_layout_action.setText("Mở bố cục cơ bản" if vi else "Basic layout")
            self.expand_all_action.setText("Mở tất cả" if vi else "Expand all")
            self.reset_layout_action.setText("Khôi phục bố cục" if vi else "Reset layout")
            self.token_policy_button.setText("Xem chính sách token" if vi else "Show token policy")
            self.follow_log_checkbox.setText("Theo dòng mới nhất" if vi else "Follow latest")
            self.clear_run_log_button.setText("Xóa" if vi else "Clear")
            self.status_tabs.setTabText(0, "Live")
            self.status_tabs.setTabText(1, "Môi trường" if vi else "Environment")
            advanced_names = ("Hành vi live", "Thời gian", "Reset", "Phục hồi", "Submit nhanh") if vi else ("Live behavior", "Timing", "Reset", "Recovery", "Submit Fast")
            for index, name in enumerate(advanced_names):
                self.advanced_tabs.setTabText(index, name)
            live_labels = ("Tiến trình", "Bước hiện tại", "Giá trước", "Giá hiện tại", "Sự kiện mới nhất", "Lỗi gần nhất", "Lý do dừng", "Kết quả cuối") if vi else ("Process", "Current step", "Previous price", "Current price", "Latest event", "Last error", "Stop reason", "Final result")
            for index, text in enumerate(live_labels):
                self.status_key_values.set_label(index, text)
            environment_labels = ("Administrator", "Profile", "Trạng thái profile", "Khớp cửa sổ", "Client đo được", "Bộ đọc giá", "Ngưỡng OCR", "Dừng khẩn cấp") if vi else ("Administrator", "Profile", "Profile state", "Window match", "Measured client", "Price reader", "OCR threshold", "Emergency Stop")
            for index, text in enumerate(environment_labels):
                self.environment_panel.set_label(index, text)
            output_labels = ("Log sự kiện", "Log giá", "Kết quả JSON") if vi else ("Event log", "Price log", "Result JSON")
            for index, text in enumerate(output_labels):
                self.output_paths.set_label(index, text)
            self._update_responsive_header(self.viewport().width())
            self.refresh_summaries()


else:

    class RunTabView:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create RunTabView.") from _PYSIDE_IMPORT_ERROR
