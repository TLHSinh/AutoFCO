from __future__ import annotations

from typing import Any

from fc_auto.ui.i18n import translate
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
    "buy_setup",
    "environment",
    "live_behavior",
    "execute_safety",
    "live_status",
    "workflow_steps",
    "timing",
    "reset_validation",
    "recovery",
    "submit_fast",
    "logs_output",
    "command_details",
)

DEFAULT_CARD_STATE = {key: key in {"quick_start", "buy_setup"} for key in RUN_CARD_ORDER}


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
            self.layout_root.addStretch(1)
            self.setWidget(self.page)
            self.reflow(420)

        def _build_page_menu(self) -> None:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.addStretch(1)
            self.layout_menu_button = QToolButton()
            self.layout_menu_button.setObjectName("runLayoutMenuButton")
            self.layout_menu_button.setText("...")
            self.layout_menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self.layout_menu_button.setAccessibleName("Run layout options")
            self.layout_menu = QMenu(self.layout_menu_button)
            self.collapse_all_action = self.layout_menu.addAction("Collapse all")
            self.basic_layout_action = self.layout_menu.addAction("Basic layout")
            self.expand_all_action = self.layout_menu.addAction("Expand all")
            self.reset_layout_action = self.layout_menu.addAction("Reset layout")
            self.layout_menu_button.setMenu(self.layout_menu)
            row.addWidget(self.layout_menu_button)
            self.layout_root.addLayout(row)

            self.collapse_all_action.triggered.connect(self.collapse_all)
            self.basic_layout_action.triggered.connect(self.basic_layout)
            self.expand_all_action.triggered.connect(self.expand_all)
            self.reset_layout_action.triggered.connect(self.reset_layout)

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
            self._build_buy_setup()
            self._build_environment()
            self._build_live_behavior()
            self._build_execute_safety()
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

            self.quick_grid = ResponsiveGrid(
                (
                    owner.run_normalize_button,
                    owner.run_inspect_button,
                    owner.run_focus_game_button,
                    owner.live_control_panel.monitor_button,
                    owner.live_control_panel.execute_button,
                    owner.live_control_panel.stop_live_button,
                    owner.live_control_panel.emergency_stop_live_button,
                )
            )
            self._responsive_grids.append(self.quick_grid)
            card = self._add_card("quick_start", "Quick Start", self.quick_grid)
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
                    ("Geometry", self.environment_values["geometry"]),
                    ("Profile", self.environment_values["profile"]),
                    ("Status", self.environment_values["status"]),
                    ("Match", self.environment_values["match"]),
                    ("Measured", self.environment_values["measured"]),
                    ("Canonical", self.environment_values["canonical"]),
                    ("Delta", self.environment_values["delta"]),
                    ("Tolerance", self.environment_values["tolerance"]),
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
            self._add_card("environment", "Environment / Profile", content, summary="Not inspected")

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
                row = QHBoxLayout(row_widget)
                row.setContentsMargins(0, 0, 0, 0)
                row.setSpacing(8)
                checkbox.setMinimumSize(24, 24)
                label.setWordWrap(True)
                row.addWidget(checkbox, 0, Qt.AlignmentFlag.AlignTop)
                row.addWidget(label, 1)
                layout.addWidget(row_widget)
            card = self._add_card("execute_safety", "Execute Safety", content)
            self.owner.execute_safety_section = card
            self.owner.execute_ack_container = content

        def _build_live_status(self) -> None:
            status = self.owner.live_status_panel
            rows = [
                (status.field_labels[key].text(), status.values[key])
                for key in status.values
            ]
            self.status_key_values = KeyValuePanel(rows)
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
                layout.addWidget(label)
            owner.admin_status_badge = QLabel()
            owner.current_mode_badge = QLabel("Monitor-Test / Execute BUY")
            owner.window_normalized_badge = QLabel("-")
            owner.geometry_inspected_badge = QLabel("-")
            owner.ocr_benchmark_badge = QLabel("-")
            owner.profile_validated_badge = QLabel("-")
            owner.monitor_result_badge = QLabel("-")
            owner.execute_armed_badge = QLabel("-")
            card = self._add_card("workflow_steps", "BUY Workflow Steps", content)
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
                card = self._add_card(key, title, content)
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
            card = self._add_card("logs_output", "Logs & Output", content)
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
            card = self._add_card("command_details", "Command Details", content)
            owner.command_preview_section = card

        def collapse_all(self) -> None:
            for card in self.cards.values():
                card.set_expanded(False)
            self.owner._remember_run_section_state("layout")

        def basic_layout(self) -> None:
            for key, card in self.cards.items():
                card.set_expanded(key in {"quick_start", "buy_setup"})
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
            elif width < 520:
                self._mode = "compact"
                quick_columns = 2
                other_columns = 1
                stacked_forms = False
                stacked_values = False
            elif width < 760:
                self._mode = "comfortable"
                quick_columns = 3
                other_columns = 2
                stacked_forms = False
                stacked_values = False
            else:
                self._mode = "wide"
                quick_columns = 4
                other_columns = 3
                stacked_forms = False
                stacked_values = False

            self.quick_grid.reflow(quick_columns)
            for grid in (self.quick_window_grid, self.logs_grid):
                grid.reflow(other_columns)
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

            self.collapse_all_action.setText("Thu gọn tất cả" if vietnamese else "Collapse all")
            self.basic_layout_action.setText("Mở chế độ cơ bản" if vietnamese else "Basic layout")
            self.expand_all_action.setText("Mở tất cả" if vietnamese else "Expand all")
            self.reset_layout_action.setText(
                "Khôi phục bố cục mặc định" if vietnamese else "Reset layout"
            )
            self.token_policy_button.setText(
                "Xem chính sách token" if vietnamese else "Show token policy"
            )
            environment_labels = (
                (
                    "Admin",
                    "Kích thước game",
                    "Profile",
                    "Trạng thái",
                    "Kiểu khớp",
                    "Đo được",
                    "Chuẩn",
                    "Sai lệch",
                    "Dung sai",
                    "OCR",
                    "Độ tin cậy",
                    "Hotkey",
                )
                if vietnamese
                else (
                    "Admin",
                    "Game geometry",
                    "Profile",
                    "Status",
                    "Match",
                    "Measured",
                    "Canonical",
                    "Delta",
                    "Tolerance",
                    "OCR",
                    "Confidence",
                    "Hotkey",
                )
            )
            for index, text in enumerate(environment_labels):
                self.environment_panel.set_label(index, text)
            status_labels = (
                (
                    "Workflow",
                    "An toàn",
                    "Profile",
                    "Trạng thái profile",
                    "Kích thước vật lý",
                    "Nguồn OCR",
                    "Ngưỡng OCR",
                    "Giá trước",
                    "Giá hiện tại",
                    "Đã phát hiện reset",
                    "Click giá tối đa",
                    "Click xác nhận",
                    "Kết quả xác minh",
                    "Dòng lệnh mua",
                    "Số lượng",
                    "Lý do dừng",
                    "Lỗi gần nhất",
                )
                if vietnamese
                else (
                    "Workflow",
                    "Safety",
                    "Profile",
                    "Profile status",
                    "Physical client",
                    "OCR source",
                    "OCR threshold",
                    "Last price",
                    "Current price",
                    "Reset detected",
                    "Max-price clicks",
                    "Confirm clicks",
                    "Verification",
                    "Order row",
                    "Order quantity",
                    "Stop reason",
                    "Last error",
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
            self.owner.live_control_panel.emergency_stop_live_button.setToolTip(
                "Alt+S hoạt động kể cả khi phần này đang thu gọn hoặc UI không được focus."
                if vietnamese
                else "Alt+S remains available even when this section is collapsed or the UI is not focused."
            )

        def update_environment(self) -> None:
            owner = self.owner
            profile = owner.profile_state
            unknown = "Chưa kiểm tra" if owner.live_config.language == "vi" else "Not inspected"
            canonical = profile.canonical_physical_client
            measured = profile.physical_client
            short_profile = canonical if canonical != "unknown" else unknown
            if canonical == "1600x900":
                short_profile = "1600x900 laptop"
            elif canonical == "1920x1080":
                short_profile = "1920x1080 external"
            match = profile.geometry_match_status
            if match == "not inspected":
                match = unknown
            values = self.environment_values
            values["admin"].setText("OK" if owner.admin_enabled else "BLOCKED")
            values["geometry"].setText(measured if measured != "unknown" else unknown)
            values["profile"].setText(short_profile)
            values["profile"].setToolTip(profile.profile_id)
            values["status"].setText(profile.status if profile.status != "unknown" else unknown)
            values["match"].setText(match)
            values["measured"].setText(measured if measured != "unknown" else unknown)
            values["canonical"].setText(canonical if canonical != "unknown" else unknown)
            values["delta"].setText(profile.measured_delta if profile.measured_delta != "unknown" else "-")
            values["tolerance"].setText(profile.profile_match_tolerance_px if profile.profile_match_tolerance_px != "unknown" else "-")
            values["ocr"].setText("digit-template")
            values["confidence"].setText(profile.ocr_threshold)
            values["hotkey"].setText(owner.live_config.emergency_stop_hotkey)
            summary = short_profile
            if profile.is_validated:
                summary += " / validated"
            self.cards["environment"].set_summary(summary)

        def update_live_status_summary(self) -> None:
            status = self.owner.live_status_panel
            state = status.workflow_state_value.text() or "IDLE"
            current = status.current_max_price_value.text()
            error = status.last_error_value.text()
            if error not in {"", "-"}:
                summary = f"Error / {error}"
            elif current not in {"", "-"}:
                summary = f"{state} / {current}"
            else:
                summary = state.title() if state == "IDLE" else state
            self.cards["live_status"].set_summary(summary)


else:

    class RunTabView:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create RunTabView.") from _PYSIDE_IMPORT_ERROR
