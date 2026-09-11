from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.ui import main_window as main_window_module
from fc_auto.ui.execute_preflight import (
    ExecutePreflightCheck,
    ExecutePreflightResult,
    PREFLIGHT_BLOCKED,
    PREFLIGHT_PASS,
    PREFLIGHT_WARN,
)
from fc_auto.ui.live_buy_models import (
    BUY_SPEED_PRESET_TIMINGS,
    LiveBuyUiConfig,
    UiProfileState,
    apply_buy_speed_preset,
    apply_workflow_defaults,
    detect_buy_speed_preset,
    validate_hhmmss,
)
from fc_auto.ui.live_buy_event_parser import ParsedLiveBuyEvent
from fc_auto.ui.i18n import translate
from fc_auto.ui.settings_store import SettingsStore
from fc_auto.ui.theme import (
    THEME_IDS,
    build_app_stylesheet,
    contrast_ratio,
    normalize_theme_id,
    theme_tokens,
)
from fc_auto.ui.window_focus_helper import FocusWindowResult


PYSIDE_AVAILABLE = main_window_module.PYSIDE_AVAILABLE
if PYSIDE_AVAILABLE:
    from PySide6.QtWidgets import QApplication


def _matched_inspect_payload(*, match_mode: str = "tolerance", status: str = "validated") -> dict[str, object]:
    measured_height = 901 if match_mode == "tolerance" else 900
    delta_height = 1 if match_mode == "tolerance" else 0
    return {
        "status": "matched",
        "physical_client_width": 1600,
        "physical_client_height": measured_height,
        "selected_profile": {
            "profile_id": "fc_online_1600x900_physical_laptop_scale125",
            "environment_name": "laptop_1920x1080_scale125",
            "physical_client_width": 1600,
            "physical_client_height": 900,
            "fixed_profile": (
                "configs/fixed_profiles/"
                "fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json"
            ),
            "digit_template_dir": "configs/ocr_digit_templates/fc_online_1600x900_physical/v1",
            "status": status,
            "coordinate_mode": "physical",
            "digit_template_min_confidence": {"buy.max_price": 0.5},
        },
        "profile_match_mode": match_mode,
        "profile_match_tolerance_px": 6,
        "measured_physical_client_width": 1600,
        "measured_physical_client_height": measured_height,
        "canonical_physical_client_width": 1600,
        "canonical_physical_client_height": 900,
        "measured_delta_width": 0,
        "measured_delta_height": delta_height,
        "profile_match_warning": (
            "Selected canonical profile by size tolerance. Coordinates remain canonical; "
            "no runtime scaling is applied."
        )
        if match_mode == "tolerance"
        else "",
    }


class LiveBuyUiModelTests(unittest.TestCase):
    def test_buy_speed_presets_apply_only_documented_timing_values(self) -> None:
        expected = {
            "speed_1": (500, 200, 100),
            "speed_2": (250, 150, 50),
            "speed_3": (50, 80, 50),
        }
        for preset_id, timings in expected.items():
            with self.subTest(preset_id=preset_id):
                config = LiveBuyUiConfig(favorite_row_index=7, reset_ratio_min=0.8)
                apply_buy_speed_preset(config, preset_id)
                self.assertEqual(
                    (
                        config.after_open_click_ms,
                        config.after_cancel_click_ms,
                        config.order_row_ocr_retry_delay_ms,
                    ),
                    timings,
                )
                self.assertEqual(config.favorite_row_index, 7)
                self.assertEqual(config.reset_ratio_min, 0.8)
                self.assertEqual(detect_buy_speed_preset(config), preset_id)

    def test_manual_timing_values_are_reported_as_custom(self) -> None:
        config = LiveBuyUiConfig(after_open_click_ms=321)
        self.assertEqual(detect_buy_speed_preset(config), "custom")

    def test_sell_defaults_match_validated_ui_command_profile(self) -> None:
        config = apply_workflow_defaults(LiveBuyUiConfig(), "sell")
        self.assertEqual(config.reset_ratio_min, 0.60)
        self.assertEqual(config.success_quantity_less_than, 3)
        self.assertEqual(config.timeout_recovery_max_attempts, 20)
        self.assertEqual(config.after_min_price_click_ms, 150)
        self.assertEqual(config.post_submit_reopen_delay_ms, 700)
        self.assertFalse(config.submit_fast_skip_confirm_button_ready)

    def test_time_input_accepts_hhmmss_and_rejects_other_formats(self) -> None:
        self.assertEqual(validate_hhmmss("23:59:59"), "23:59:59")
        for value in ("23:59", "24:00:00", "3:5:0"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_hhmmss(value)

    def test_missing_translation_key_falls_back_safely(self) -> None:
        self.assertEqual(translate("missing.example", "vi"), "missing.example")
        self.assertEqual(translate("tab.run", "unknown"), "Run")

    def test_execute_preflight_result_reports_blocked_rows(self) -> None:
        result = ExecutePreflightResult(
            (
                ExecutePreflightCheck("Admin", PREFLIGHT_PASS, "PASS", "OK"),
                ExecutePreflightCheck(
                    "Profile",
                    PREFLIGHT_BLOCKED,
                    "PROFILE_NOT_VALIDATED",
                    "Profile is not validated.",
                ),
            )
        )

        self.assertFalse(result.can_continue)
        self.assertEqual(result.primary_block_reason, "PROFILE_NOT_VALIDATED")
        self.assertEqual(result.to_dict()["blocked"][0]["reason_code"], "PROFILE_NOT_VALIDATED")

    def test_extract_last_json_object_prefers_inspect_result_payload(self) -> None:
        text = (
            "PROFILE_AUTO_MATCH_TOLERANCE - metadata={not json}\n"
            + json.dumps({"status": "intermediate", "selected_profile": {"profile_id": "old"}})
            + "\n"
            + json.dumps(_matched_inspect_payload(), indent=2)
        )

        payload = main_window_module.extract_last_json_object(text)

        self.assertIsNotNone(payload)
        self.assertEqual(payload["status"], "matched")
        self.assertEqual(
            payload["selected_profile"]["profile_id"],
            "fc_online_1600x900_physical_laptop_scale125",
        )


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class LiveBuyMainWindowTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_required_tabs_and_default_buy_controls_exist(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.resize(700, 640)
        window.apply_language("vi")
        self._app.processEvents()
        tabs = [window.tabs.tabText(index) for index in range(window.tabs.count())]
        self.assertEqual(tabs, ["Chạy", "Chẩn đoán", "Hiệu chỉnh", "Nhật ký", "Cài đặt"])
        self.assertEqual(window.live_control_panel.monitor_button.text(), "Chạy thử")
        self.assertEqual(window.live_control_panel.execute_button.text(), "Chạy mua thật")
        self.assertNotIn("SELL", window.live_config_panel.title())

    def test_timing_presets_update_fields(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.live_config_panel.after_open_input.setValue(9999)
        window.live_config_panel.apply_safe_preset()
        self.assertEqual(window.live_config_panel.after_open_input.value(), 500)
        window.live_config_panel.apply_fast_preset()
        self.assertEqual(window.live_config_panel.submit_fast_wait_input.value(), 20)

    def test_workflow_selector_switches_ui_and_invalidates_old_inspection(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.profile_state.status = "validated"
        window.profile_state.last_inspect_time = "2026-09-11T10:00:00+07:00"
        panel = window.live_config_panel

        panel.workflow_combo.setCurrentIndex(panel.workflow_combo.findData("sell"))
        self._app.processEvents()

        self.assertEqual(window.live_config.workflow, "sell")
        self.assertEqual(window.profile_state.status, "unknown")
        self.assertEqual(window.profile_state.last_inspect_time, "never")
        self.assertEqual(panel.success_quantity_input.value(), 3)
        self.assertEqual(panel.reset_ratio_min_input.value(), 0.60)
        self.assertEqual(panel.order_row_retry_limit_input.value(), 5)
        self.assertEqual(window.live_control_panel.execute_button.text(), "Chạy bán thật")
        self.assertIn("CONFIRM_SINGLE_SELL", window.live_control_panel.submit_token_policy_label.text())
        self.assertEqual(
            window.live_status_panel.field_labels["max_price_click_count"].text(),
            "Số click giá tối thiểu",
        )
        self.assertIn(
            "--after-min-price-click-ms",
            panel.after_max_price_input.toolTip(),
        )

    def test_sell_selection_builds_sell_execute_command(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        panel = window.live_config_panel
        panel.workflow_combo.setCurrentIndex(panel.workflow_combo.findData("sell"))
        config = window._collect_live_config()
        config.allow_submit_sell = True

        built = window.command_builder.execute(config)

        self.assertEqual(built.as_list()[0], "scripts/run_live_sell_workflow.py")
        self.assertEqual(built.arming_phrase, "ARM SINGLE SELL")

    def test_buy_configuration_speed_selector_applies_all_three_presets(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        panel = window.live_config_panel

        for preset_id, expected in BUY_SPEED_PRESET_TIMINGS.items():
            with self.subTest(preset_id=preset_id):
                panel.speed_preset_combo.setCurrentIndex(
                    panel.speed_preset_combo.findData(preset_id)
                )
                self._app.processEvents()
                self.assertEqual(panel.after_open_input.value(), expected["after_open_click_ms"])
                self.assertEqual(panel.after_cancel_input.value(), expected["after_cancel_click_ms"])
                self.assertEqual(
                    panel.order_row_retry_input.value(),
                    expected["order_row_ocr_retry_delay_ms"],
                )
                self.assertEqual(window._collect_live_config().speed_preset, preset_id)

    def test_manual_advanced_speed_edit_marks_selector_custom(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        panel = window.live_config_panel

        panel.after_open_input.setValue(321)
        self._app.processEvents()

        self.assertEqual(panel.speed_preset_combo.currentData(), "custom")
        self.assertIn("Tùy chỉnh", panel.speed_preset_hint.text())

    def test_profile_status_renders_validated_threshold(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.profile_state = UiProfileState(
            profile_id="laptop",
            status="validated",
            physical_client="1600x900",
            canonical_physical_client="1600x900",
            fixed_profile_path="configs/fixed_profiles/laptop.fixed.json",
            digit_template_dir="configs/ocr_digit_templates/laptop/v1",
            ocr_threshold="0.5",
        )
        window._render_profile_state()
        self.assertEqual(window.profile_display_values["status"].text(), "validated")
        self.assertEqual(window.profile_display_values["threshold"].text(), "0.5")

    def test_1920_registry_threshold_is_enriched_into_ui_profile_state(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.profile_state.profile_id = "fc_online_1920x1080_physical_external_scale150"

        window._enrich_profile_from_registry()
        window._render_profile_state()

        self.assertEqual(window.profile_state.ocr_threshold, "0.65")
        self.assertEqual(window.profile_display_values["threshold"].text(), "0.65")

    def test_sell_1600_registry_capability_remains_unvalidated_in_ui(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        panel = window.live_config_panel
        panel.workflow_combo.setCurrentIndex(panel.workflow_combo.findData("sell"))
        window.profile_state.profile_id = "fc_online_1600x900_physical_laptop_scale125"

        window._enrich_profile_from_registry()

        self.assertEqual(window.profile_state.status, "unvalidated")
        self.assertEqual(window.profile_state.ocr_threshold, "0.5")

    def test_tolerance_profile_match_renders_warning_not_blocked(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window._on_live_event(
            ParsedLiveBuyEvent(
                raw_line="",
                event_time="12:00:00",
                event_name="PROFILE_AUTO_MATCH_TOLERANCE",
                message="",
                metadata={
                    "measured": "1600x901",
                    "canonical": "1600x900",
                    "delta_width": 0,
                    "delta_height": 1,
                    "tolerance_px": 6,
                    "profile_match_warning": "Selected canonical profile by size tolerance. Coordinates remain canonical; no runtime scaling is applied.",
                },
            )
        )
        window._on_live_event(
            ParsedLiveBuyEvent(
                raw_line="",
                event_time="12:00:01",
                event_name="GEOMETRY_PROFILE_MATCH_FOUND",
                message="",
                metadata={
                    "profile_id": "laptop",
                    "status": "validated",
                    "fixed_profile": "configs/fixed_profiles/laptop.fixed.json",
                },
            )
        )

        self.assertEqual(window.profile_state.geometry_match_status, "Tolerance / Dung sai")
        self.assertEqual(window.profile_display_values["physical_client"].text(), "1600x901")
        self.assertEqual(window.profile_display_values["canonical_client"].text(), "1600x900")
        self.assertIn("Selected canonical profile", window.profile_display_values["match"].text())
        self.assertTrue(window.profile_state.is_validated)

    def test_execute_preflight_warns_for_validated_tolerance_match(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.profile_state = UiProfileState(
            profile_id="laptop",
            status="validated",
            physical_client="1600x901",
            canonical_physical_client="1600x900",
            measured_delta="+0 x +1 px",
            profile_match_tolerance_px="6 px",
            profile_match_warning="Selected canonical profile by size tolerance. Coordinates remain canonical; no runtime scaling is applied.",
            fixed_profile_path="configs/fixed_profiles/laptop.fixed.json",
            digit_template_dir="configs/ocr_digit_templates/laptop/v1",
            last_inspect_time="2026-08-11T12:00:00+07:00",
            geometry_match_status="Tolerance / Dung sai",
        )
        window.live_control_panel.execute_ack_checkbox.setChecked(True)
        window.live_control_panel.submit_fast_skip_ack_checkbox.setChecked(True)

        result = window._build_execute_preflight(LiveBuyUiConfig(allow_submit_buy=True))
        profile_check = next(check for check in result.checks if check.check_name == "Profile validated")

        self.assertTrue(result.can_continue)
        self.assertEqual(profile_check.result, PREFLIGHT_WARN)
        self.assertEqual(profile_check.reason_code, "PROFILE_MATCH_TOLERANCE")

    def test_matched_inspect_json_updates_geometry_state_and_execute_preflight(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window._inspect_output_chunks = [
            "GEOMETRY_INSPECT_STARTED\n",
            "PROFILE_AUTO_MATCH_TOLERANCE - measured=1600x901 canonical=1600x900\n",
            json.dumps(_matched_inspect_payload(), indent=2),
        ]

        self.assertTrue(window._finalize_inspect_geometry_state(0))
        self.assertEqual(window.geometry_inspected_badge.text(), "Geometry inspected: pass")
        self.assertEqual(window.profile_state.profile_id, "fc_online_1600x900_physical_laptop_scale125")
        self.assertEqual(window.profile_state.status, "validated")
        self.assertEqual(window.profile_state.physical_client, "1600x901")
        self.assertEqual(window.profile_state.canonical_physical_client, "1600x900")
        self.assertEqual(window.profile_state.measured_delta, "+0 x +1 px")
        self.assertEqual(window.profile_state.profile_match_tolerance_px, "6 px")
        self.assertEqual(window.profile_state.ocr_threshold, "0.5")
        self.assertEqual(window.profile_state.geometry_match_status, "Tolerance / Dung sai")

        window.live_control_panel.execute_ack_checkbox.setChecked(True)
        window.live_control_panel.submit_fast_skip_ack_checkbox.setChecked(True)
        result = window._build_execute_preflight(LiveBuyUiConfig(allow_submit_buy=True))
        reason_codes = {check.reason_code for check in result.checks}
        self.assertNotIn("GEOMETRY_NOT_INSPECTED", reason_codes)
        self.assertNotIn("PROFILE_STATUS_UNKNOWN", reason_codes)
        self.assertTrue(result.can_continue)

    def test_smart_execute_missing_ack_blocks_before_normalize(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.live_control_panel.execute_ack_checkbox.setChecked(False)

        with (
            patch.object(window.process_runner, "start") as start_process,
            patch.object(window, "_show_user_warning"),
        ):
            window._on_execute_buy()

        start_process.assert_not_called()
        log = window.live_log_panel.live_log.toPlainText()
        self.assertIn("SMART_EXECUTE_BUTTON_CLICKED", log)
        self.assertIn("SMART_EXECUTE_EARLY_BLOCKED", log)
        self.assertIn("EXECUTE_ACK_NOT_CHECKED", log)
        self.assertTrue(window.execute_safety_section.is_expanded)
        self.assertTrue(window.live_control_panel.execute_ack_checkbox.property("attention"))

    def test_smart_execute_runs_normalize_then_inspect_then_execute_preparation(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.live_control_panel.execute_ack_checkbox.setChecked(True)
        window.live_control_panel.submit_fast_skip_ack_checkbox.setChecked(True)
        started: list[list[str]] = []
        preflight_reasons: list[set[str]] = []
        prepared: list[tuple[list[str], str, str]] = []

        def fake_start(arguments: list[str], **_kwargs: object) -> None:
            started.append(arguments)

        def accept_preflight(result: object) -> bool:
            preflight_reasons.append({check.reason_code for check in result.checks})
            return True

        def prepare_live(command: object, *, kind: str, arming_phrase: str) -> bool:
            prepared.append((command.as_list(), kind, arming_phrase))
            return True

        with (
            patch.object(window.process_runner, "start", side_effect=fake_start),
            patch.object(window, "_show_execute_preflight_dialog", side_effect=accept_preflight),
            patch.object(window, "_confirm_execute_start", return_value=True),
            patch.object(window, "_prepare_live_run", side_effect=prepare_live),
        ):
            window._on_execute_buy()
            self.assertEqual(window.current_process_kind, "smart_normalize")
            self.assertIn("scripts/check_game_window.py", started[0])
            self.assertIn("--normalize-window", started[0])

            window._on_live_process_finished(0)
            self.assertEqual(window.current_process_kind, "smart_inspect")
            self.assertIn("scripts/inspect_game_geometry.py", started[1])

            window._inspect_output_chunks = [json.dumps(_matched_inspect_payload(), indent=2)]
            window._on_live_process_finished(0)

        self.assertEqual(len(started), 2)
        self.assertEqual(prepared[0][1], "execute")
        self.assertEqual(prepared[0][2], "ARM SINGLE BUY")
        execute_command = prepared[0][0]
        self.assertIn("scripts/run_live_buy_workflow.py", execute_command)
        self.assertIn("--allow-submit-buy", execute_command)
        self.assertIn("CONFIRM_SINGLE_BUY", execute_command)
        self.assertIn("TRUST_BUY_MAX_PRICE_CLICK", execute_command)
        self.assertNotIn("GEOMETRY_NOT_INSPECTED", preflight_reasons[0])
        self.assertEqual(window.profile_state.status, "validated")
        log = window.live_log_panel.live_log.toPlainText()
        self.assertIn("SMART_EXECUTE_NORMALIZE_STARTED", log)
        self.assertIn("SMART_EXECUTE_NORMALIZE_SUCCEEDED", log)
        self.assertIn("SMART_EXECUTE_INSPECT_STARTED", log)
        self.assertIn("SMART_EXECUTE_INSPECT_SUCCEEDED", log)
        self.assertIn("SMART_EXECUTE_PREFLIGHT_PASSED", log)
        self.assertIn("SMART_EXECUTE_PROCESS_STARTED", log)

    def test_runtime_timer_starts_with_smart_execute_setup(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.live_control_panel.execute_ack_checkbox.setChecked(True)
        window.live_control_panel.submit_fast_skip_ack_checkbox.setChecked(True)

        with patch.object(window.process_runner, "start"):
            window._on_execute_buy()

        self.assertEqual(window._runtime_stage, "NORMALIZING")
        self.assertTrue(window._runtime_timer.isActive())
        self.assertIn("Đang chuẩn hóa", window.run_view.runtime_indicator_label.text())
        self.assertEqual(window.live_control_panel.execute_button.property("runtimeState"), "preparing")
        self.assertEqual(window.live_control_panel.execute_button.text(), "Đang chuẩn bị...")

    def test_runtime_stage_execute_makes_execute_button_green_active(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        window._set_runtime_stage("EXECUTING_BUY", start=True)

        button = window.live_control_panel.execute_button
        self.assertEqual(button.property("runtimeState"), "executing")
        self.assertEqual(button.text(), "Đang mua thật...")
        self.assertFalse(button.isEnabled())
        self.assertIn("Đang mua thật", window.run_view.runtime_indicator_label.text())

    def test_runtime_stage_finish_stops_timer_and_restores_execute_label(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        window._set_runtime_stage("EXECUTING_BUY", start=True)
        window._set_runtime_stage("FINISHED", terminal=True)

        self.assertFalse(window._runtime_timer.isActive())
        self.assertEqual(window.live_control_panel.execute_button.property("runtimeState"), "idle")
        self.assertEqual(window.live_control_panel.execute_button.text(), "Chạy mua thật")
        self.assertIn("Hoàn tất", window.run_view.runtime_indicator_label.text())

    def test_monitor_process_started_sets_monitor_runtime_without_submit_tokens(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        command = window.command_builder.monitor_test(window._collect_live_config())

        with patch.object(window.process_runner, "start"):
            self.assertTrue(
                window._start_command(
                    command,
                    kind="monitor",
                    arming_phrase="ARM BUY MONITOR TEST",
                )
            )

        self.assertEqual(window._runtime_stage, "MONITOR_TEST")
        self.assertEqual(window.live_control_panel.monitor_button.property("runtimeState"), "monitor")
        self.assertIn("Đang chạy thử", window.run_view.runtime_indicator_label.text())
        joined = " ".join(command.as_list())
        self.assertNotIn("CONFIRM_SINGLE_BUY", joined)
        self.assertNotIn("TRUST_BUY_MAX_PRICE_CLICK", joined)

    def test_smart_execute_normalize_failure_stops_before_inspect(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.live_control_panel.execute_ack_checkbox.setChecked(True)
        window.live_control_panel.submit_fast_skip_ack_checkbox.setChecked(True)
        started: list[list[str]] = []

        with (
            patch.object(window.process_runner, "start", side_effect=lambda args, **_kwargs: started.append(args)),
            patch.object(window, "_show_user_warning"),
        ):
            window._on_execute_buy()
            window._on_live_process_finished(1)

        self.assertEqual(len(started), 1)
        self.assertEqual(window.current_process_kind, "")
        log = window.live_log_panel.live_log.toPlainText()
        self.assertIn("SMART_EXECUTE_NORMALIZE_FAILED", log)
        self.assertNotIn("SMART_EXECUTE_INSPECT_STARTED", log)

    def test_smart_execute_unvalidated_profile_stops_before_execute(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.live_control_panel.execute_ack_checkbox.setChecked(True)
        window.live_control_panel.submit_fast_skip_ack_checkbox.setChecked(True)
        window.profile_state = UiProfileState(
            profile_id="laptop",
            status="unvalidated",
            physical_client="1600x900",
            canonical_physical_client="1600x900",
            fixed_profile_path="configs/fixed_profiles/laptop.fixed.json",
            digit_template_dir="configs/ocr_digit_templates/laptop/v1",
            last_inspect_time="2026-08-11T12:00:00+07:00",
            geometry_match_status="exact match",
        )

        with (
            patch.object(window, "_prepare_live_run") as prepare_live,
            patch.object(window, "_show_execute_blocked") as show_blocked,
        ):
            continued = window._continue_smart_execute_after_inspect(LiveBuyUiConfig(allow_submit_buy=True))

        self.assertFalse(continued)
        prepare_live.assert_not_called()
        show_blocked.assert_called_once()
        log = window.live_log_panel.live_log.toPlainText()
        self.assertIn("PROFILE_NOT_VALIDATED", log)
        self.assertNotIn("SMART_EXECUTE_PROCESS_STARTED", log)

    def test_inspect_final_json_is_preferred_over_prior_event_lines(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window._on_live_event(
            ParsedLiveBuyEvent(
                raw_line="",
                event_time="12:00:00",
                event_name="GEOMETRY_PROFILE_MATCH_FOUND",
                message="",
                metadata={
                    "profile_id": "fc_online_1600x900_physical_laptop_scale125",
                    "status": "unvalidated",
                    "fixed_profile": "configs/fixed_profiles/laptop.fixed.json",
                },
            )
        )
        window._inspect_output_chunks = [json.dumps(_matched_inspect_payload(status="validated"), indent=2)]

        self.assertTrue(window._finalize_inspect_geometry_state(0))
        self.assertEqual(window.profile_state.status, "validated")

    def test_inspect_event_line_match_is_fallback_when_final_json_missing(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window._on_live_event(
            ParsedLiveBuyEvent(
                raw_line="",
                event_time="12:00:00",
                event_name="PROFILE_AUTO_MATCH_EXACT",
                message="",
                metadata={
                    "measured": "1920x1080",
                    "canonical": "1920x1080",
                    "tolerance_px": 6,
                },
            )
        )
        window._on_live_event(
            ParsedLiveBuyEvent(
                raw_line="",
                event_time="12:00:01",
                event_name="GEOMETRY_PROFILE_MATCH_FOUND",
                message="",
                metadata={
                    "profile_id": "fc_online_1920x1080_physical_external_scale150",
                    "status": "validated",
                    "fixed_profile": "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json",
                },
            )
        )
        window._inspect_output_chunks = ["PROFILE_AUTO_MATCH_EXACT - selected_profile_status=validated\n"]

        self.assertTrue(window._finalize_inspect_geometry_state(0))
        self.assertEqual(window.geometry_inspected_badge.text(), "Geometry inspected: pass")

    def test_inspect_exit_zero_without_matched_json_or_events_does_not_mark_inspected(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window._inspect_output_chunks = ["GEOMETRY_INSPECT_STARTED\n", '{"status": "no_match"}\n']

        self.assertFalse(window._finalize_inspect_geometry_state(0))
        self.assertEqual(window.geometry_inspected_badge.text(), "Geometry inspected: fail")
        self.assertEqual(window.profile_state.last_inspect_time, "never")
        self.assertEqual(window.profile_state.status, "unknown")

    def test_nonzero_exit_with_matched_json_does_not_mark_inspected(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window._inspect_output_chunks = [json.dumps(_matched_inspect_payload(), indent=2)]

        self.assertFalse(window._finalize_inspect_geometry_state(1))
        self.assertEqual(window.geometry_inspected_badge.text(), "Geometry inspected: fail")
        self.assertEqual(window.profile_state.last_inspect_time, "never")

    def test_benchmark_json_renders_pass(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        with TemporaryDirectory() as tmp:
            window.project_root = Path(tmp)
            output = Path(tmp) / "exports/diagnostics/digit_template_benchmark_buy_max_price_1920x1080.json"
            output.parent.mkdir(parents=True)
            output.write_text(
                json.dumps(
                    {
                        "total_images": 64,
                        "exact_text_accuracy": 1.0,
                        "exact_base_value_accuracy": 1.0,
                        "false_accept_count": 0,
                        "no_read_count": 0,
                        "average_latency_ms": 66.4,
                    }
                ),
                encoding="utf-8",
            )
            window._render_benchmark_result("1920x1080")
        self.assertIn("PASS", window.benchmark_result_value.text())

    def test_diagnostics_uses_progressive_disclosure_and_no_duplicate_monitor_action(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        self.assertTrue(window.diagnostics_quick_card.is_expanded)
        self.assertTrue(window.diagnostics_result_card.is_expanded)
        self.assertFalse(window.diagnostics_technical_card.is_expanded)
        self.assertFalse(window.diagnostics_advanced_card.is_expanded)
        self.assertFalse(hasattr(window, "run_diagnostic_monitor_button"))
        self.assertIs(
            window.allow_unvalidated_diagnostic_checkbox.parentWidget(),
            window.diagnostics_advanced_card.content,
        )

    def test_diagnostics_states_are_friendly_and_recommend_a_next_action(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.apply_language("vi")

        window._set_diagnostics_state("running")
        self.assertIn("Đang kiểm tra", window.diagnostics_state_label.text())
        window._set_diagnostics_state("failure")
        self.assertIn("Không tìm thấy", window.diagnostics_state_label.text())
        self.assertIn("Chuẩn hóa", window.diagnostics_recommendation_label.text())

    def test_settings_are_grouped_translated_and_advanced_is_collapsed(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.apply_language("vi")

        self.assertEqual(window.settings_appearance_card.toggle_button.text(), "Giao diện")
        self.assertEqual(window.settings_live_card.toggle_button.text(), "Chạy live")
        self.assertEqual(window.settings_safety_card.toggle_button.text(), "An toàn")
        self.assertEqual(window.settings_advanced_card.toggle_button.text(), "Nâng cao")
        self.assertFalse(window.settings_advanced_card.is_expanded)
        self.assertEqual(window.save_settings_button.text(), "Lưu cài đặt")
        self.assertEqual(window.load_settings_button.text(), "Tải lại cài đặt")

    def test_settings_live_controls_mirror_authoritative_run_controls(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        window.settings_focus_game_checkbox.setChecked(False)
        self.assertFalse(window.focus_game_checkbox.isChecked())
        window.focus_game_checkbox.setChecked(True)
        self.assertTrue(window.settings_focus_game_checkbox.isChecked())
        window.settings_live_visibility_combo.setCurrentIndex(2)
        self.assertEqual(window.live_visibility_combo.currentData(), "keep_visible")

    def test_operational_tabs_reflow_at_supported_widths(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        for width in (320, 360, 480, 620, 760):
            window.resize(width, 600)
            self._app.processEvents()
            self.assertLessEqual(window.minimumWidth(), 300)
            self.assertEqual(
                window.diagnostics_tab.horizontalScrollBarPolicy(),
                main_window_module.Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
            )
            self.assertEqual(
                window.settings_tab.horizontalScrollBarPolicy(),
                main_window_module.Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
            )

    def test_all_five_tabs_remain_responsive_at_final_audit_widths(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        for width in (300, 320, 360, 480, 620, 760, 1000):
            window.resize(width, 560)
            self._app.processEvents()
            self.assertLessEqual(window.minimumWidth(), 300)
            for tab in (
                window.run_tab,
                window.diagnostics_tab,
                window.calibration_tab,
                window.logs_tab,
                window.settings_tab,
            ):
                self.assertTrue(tab.widgetResizable())
                self.assertEqual(
                    tab.horizontalScrollBarPolicy(),
                    main_window_module.Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
                )

    def test_log_file_open_uses_full_path_property_not_elided_filename(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        full_path = "exports/logs/live_events.jsonl"
        window.live_log_panel.event_log_path_value.setText("live_events.jsonl")
        window.live_log_panel.event_log_path_value.setProperty("fullPath", full_path)

        with patch.object(window, "_open_path") as open_path:
            window.live_log_panel.open_latest_log_button.click()

        self.assertEqual(open_path.call_args.args[0], window.project_root / full_path)

    def test_custom_operational_controls_have_accessible_descriptions(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        self.assertTrue(window.calibration_panel.capture_sell_button.accessibleName())
        self.assertTrue(window.calibration_panel.capture_sell_button.accessibleDescription())
        self.assertTrue(window.live_log_panel.parsed_events.accessibleName())
        self.assertTrue(window.live_log_panel.more_button.accessibleDescription())
        self.assertEqual(
            window.diagnostics_advanced_card.toggle_button.focusPolicy(),
            main_window_module.Qt.FocusPolicy.StrongFocus,
        )

    def test_checkbox_theme_uses_native_visible_checkmark_semantics(self) -> None:
        for theme in THEME_IDS + ("light", "dark"):
            stylesheet = build_app_stylesheet(theme)
            self.assertNotIn("QCheckBox::indicator:checked", stylesheet)

    def test_theme_tokens_exist_for_all_supported_palettes(self) -> None:
        self.assertEqual(
            THEME_IDS,
            (
                "soft_light",
                "graphite_dark",
            ),
        )
        for theme in THEME_IDS:
            stylesheet = build_app_stylesheet(theme)
            tokens = theme_tokens(theme)
            self.assertIn(tokens.app_bg, stylesheet)
            self.assertIn(tokens.accent, stylesheet)
            self.assertIn(tokens.danger_bg, stylesheet)

    def test_legacy_theme_aliases_and_invalid_theme_fallback(self) -> None:
        self.assertEqual(normalize_theme_id("light"), "soft_light")
        self.assertEqual(normalize_theme_id("dark"), "graphite_dark")
        self.assertEqual(normalize_theme_id("system"), "soft_light")
        self.assertEqual(normalize_theme_id("warm_gray"), "soft_light")
        self.assertEqual(normalize_theme_id("forest_teal"), "graphite_dark")
        self.assertEqual(normalize_theme_id("not-a-theme"), "soft_light")

    def test_core_theme_contrast_pairs_are_readable(self) -> None:
        for theme in THEME_IDS:
            tokens = theme_tokens(theme)
            with self.subTest(theme=theme):
                self.assertGreaterEqual(contrast_ratio(tokens.text_primary, tokens.app_bg), 4.5)
                self.assertGreaterEqual(contrast_ratio(tokens.text_primary, tokens.surface), 4.5)
                self.assertGreaterEqual(contrast_ratio(tokens.text_secondary, tokens.surface), 3.0)
                self.assertGreaterEqual(contrast_ratio(tokens.primary_text, tokens.accent), 3.0)
                self.assertGreaterEqual(contrast_ratio(tokens.danger_text, tokens.danger), 3.0)
                self.assertGreaterEqual(contrast_ratio(tokens.success, tokens.success_bg), 3.0)
                self.assertGreaterEqual(contrast_ratio(tokens.warning, tokens.warning_bg), 3.0)

    def test_soft_light_is_layered_anti_glare_and_uses_stronger_typography(self) -> None:
        tokens = theme_tokens("soft_light")
        stylesheet = build_app_stylesheet("soft_light")
        dark_stylesheet = build_app_stylesheet("graphite_dark")

        self.assertNotEqual(tokens.app_bg, "#FFFFFF")
        self.assertNotEqual(tokens.input_bg, "#FFFFFF")
        self.assertEqual(len({tokens.app_bg, tokens.surface, tokens.input_bg}), 3)
        self.assertGreaterEqual(contrast_ratio(tokens.text_secondary, tokens.surface), 4.5)
        self.assertIn('font-family: "Segoe UI";\n        font-size: 13px;\n        font-weight: 400;', stylesheet)
        self.assertIn("font-weight: 600;", stylesheet)
        self.assertIn('font-family: "Segoe UI";\n        font-size: 13px;\n        font-weight: 400;', dark_stylesheet)

    def test_live_ui_sources_do_not_call_low_level_automation(self) -> None:
        paths = [
            Path("src/fc_auto/ui/live_buy_command_builder.py"),
            Path("src/fc_auto/ui/live_buy_process_runner.py"),
            Path("src/fc_auto/ui/live_buy_event_parser.py"),
            Path("src/fc_auto/ui/settings_store.py"),
            Path("src/fc_auto/ui/emergency_hotkey.py"),
            Path("src/fc_auto/ui/theme.py"),
        ]
        text = "\n".join(path.read_text(encoding="utf-8").lower() for path in paths)
        for forbidden in (
            "pyautogui",
            "pynput",
            "mouse_controller",
            "keyboard_controller",
            "action_executor",
            "shell=true",
        ):
            self.assertNotIn(forbidden, text)

    def test_basic_layout_is_narrow_and_advanced_sections_start_collapsed(self) -> None:
        with TemporaryDirectory() as tmp:
            window = main_window_module.MainWindow(
                settings_store=SettingsStore(Path(tmp) / "missing.json"),
                admin_checker=lambda: True,
            )
        window.resize(300, 640)
        self._app.processEvents()
        self.assertLessEqual(window.minimumWidth(), 300)
        self.assertTrue(window.run_tab.widgetResizable())
        self.assertTrue(window.quick_controls_section.is_expanded)
        self.assertTrue(window.basic_buy_setup_section.is_expanded)
        self.assertFalse(window.live_visibility_section.is_expanded)
        self.assertTrue(window.live_status_section.is_expanded)
        self.assertFalse(window.live_buy_steps_section.is_expanded)
        self.assertFalse(window.command_preview_section.is_expanded)
        window.live_visibility_section.set_expanded(True)
        self.assertFalse(window.live_config_panel.after_open_input.isHidden())
        self.assertEqual(len(window.run_sections), 8)

    def test_redundant_run_safety_header_is_hidden_at_compact_width(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.apply_language("vi")
        window.resize(300, 640)
        window._reflow_run_layout(300)
        self._app.processEvents()

        self.assertFalse(hasattr(window, "critical_safety_strip"))
        self.assertFalse(hasattr(window, "live_safety_section"))
        self.assertNotIn("live_safety", window.run_sections)
        self.assertIn("live_status", window.run_sections)
        self.assertLessEqual(window.minimumWidth(), 300)
        self.assertEqual([window.tabs.tabText(index) for index in range(window.tabs.count())],
                         ["Chạy", "Đo", "Hiệu", "Log", "Cài"])

    def test_run_section_toolbar_collapses_and_restores_basic_sections(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        window._collapse_all_run_sections()
        self.assertTrue(all(not section.is_expanded for section in window.run_sections.values()))

        window._expand_basic_run_sections()
        self.assertTrue(window.quick_controls_section.is_expanded)
        self.assertTrue(window.basic_buy_setup_section.is_expanded)
        self.assertTrue(window.run_sections["live_status"].is_expanded)
        self.assertFalse(window.command_preview_section.is_expanded)

    def test_environment_profile_uses_compact_text_and_full_tooltip(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.apply_language("vi")
        window.profile_state = UiProfileState(
            profile_id="fc_online_1600x900_physical_laptop_scale125",
            status="validated",
            physical_client="1600x901",
            canonical_physical_client="1600x900",
            measured_delta="+0 x +1 px",
            fixed_profile_path="configs/fixed_profiles/laptop.fixed.json",
            geometry_match_status="Tolerance / Dung sai",
            profile_match_warning="Tolerance selected; no runtime scaling is applied.",
        )
        window._render_safety_chips()

        profile_value = window.run_view.environment_values["profile"]
        self.assertIn("1600×900", profile_value.text())
        self.assertNotIn("fc_online_1600x900", profile_value.text())
        self.assertIn("fc_online_1600x900", profile_value.toolTip())
        self.assertIn("Dung sai", window.run_view.environment_values["match"].text())

    def test_status_keeps_live_and_environment_tabs_with_clear_labels(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.apply_language("vi")

        self.assertEqual(window.run_view.status_tabs.count(), 2)
        self.assertEqual(window.run_view.status_tabs.tabText(0), "Live")
        self.assertEqual(window.run_view.status_tabs.tabText(1), "Môi trường")
        self.assertEqual(window.run_view.status_key_values.rows[1][0].text(), "Bước hiện tại")
        self.assertEqual(window.run_view.environment_panel.rows[2][0].text(), "Trạng thái profile")

    def test_status_tabs_translate_events_and_keep_raw_code_in_tooltip(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.apply_language("vi")
        window.live_status_panel.workflow_state_value.setText("RESET_DETECTED")
        window.run_view.update_live_status_summary()

        self.assertEqual(window.run_view.live_status_values["workflow"].text(), "Đã phát hiện reset")
        self.assertEqual(window.run_view.live_status_values["workflow"].toolTip(), "RESET_DETECTED")

        window.live_status_panel.last_error_value.setText("PROFILE_GEOMETRY_REJECTED")
        window.run_view.update_live_status_summary()

        self.assertEqual(
            window.run_view.live_status_values["last_error"].text(),
            "PROFILE_GEOMETRY_REJECTED",
        )
        self.assertEqual(window.run_view.cards["live_status"].summary_label.property("summaryTone"), "danger")

    def test_execute_ack_block_expands_execute_safety_and_marks_missing_checkbox(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.show()
        self._app.processEvents()
        window.execute_safety_section.set_expanded(False)

        with patch.object(window, "_show_user_warning"):
            window._show_execute_blocked("EXECUTE_ACK_NOT_CHECKED", "Missing acknowledgement.")
        self._app.processEvents()

        self.assertTrue(window.execute_safety_section.is_expanded)
        self.assertTrue(window.live_control_panel.execute_ack_checkbox.property("attention"))
        self.assertIs(
            window.live_control_panel.execute_ack_checkbox,
            window.live_control_panel.submit_fast_skip_ack_checkbox,
        )
        self.assertFalse(window.run_view.execute_inline_warning.isHidden())
        self.assertTrue(window.live_control_panel.execute_ack_checkbox.hasFocus())

    def test_submit_fast_ack_block_marks_combined_execute_checkbox(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        with patch.object(window, "_show_user_warning"):
            window._show_execute_blocked("SUBMIT_FAST_ACK_NOT_CHECKED", "Missing acknowledgement.")

        self.assertTrue(window.live_control_panel.execute_ack_checkbox.property("attention"))
        self.assertTrue(window.live_control_panel.submit_fast_skip_ack_checkbox.property("attention"))

    def test_compact_quick_window_controls_translate_to_vietnamese_and_english(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        window.apply_language("vi")
        self.assertEqual(window.live_config_panel.next_10_minutes_button.text(), "Từ giờ +10p")
        self.assertIn("Điều khiển", window.quick_controls_section.toggle_button.text())
        window.apply_language("en")

        self.assertEqual(window.live_config_panel.next_10_minutes_button.text(), "Now +10m")
        self.assertIn("Run Control", window.quick_controls_section.toggle_button.text())

    def test_compact_side_panel_action_resizes_window(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        window._on_compact_side_panel()

        self.assertLessEqual(window.width(), 430)
        self.assertGreaterEqual(window.height(), 800)

    def test_visibility_mode_defaults_to_ask_each_time(self) -> None:
        with TemporaryDirectory() as tmp:
            window = main_window_module.MainWindow(
                settings_store=SettingsStore(Path(tmp) / "missing.json"),
                admin_checker=lambda: True,
            )

        self.assertEqual(window.live_config.live_run_ui_visibility_mode, "ask_each_time")
        self.assertEqual(window.live_visibility_combo.currentData(), "ask_each_time")

    def test_theme_selector_supports_light_dark_palette_and_preview(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        values = [window.theme_combo.itemData(index) for index in range(window.theme_combo.count())]
        self.assertEqual(values, list(THEME_IDS))
        window.theme_combo.setCurrentIndex(window.theme_combo.findData("graphite_dark"))
        self._app.processEvents()

        self.assertEqual(window.live_config.theme, "graphite_dark")
        self.assertIn("#14181E", window.styleSheet())
        self.assertIn("themeSwatchAccent", window.theme_preview_card.styleSheet())
        self.assertEqual(window.settings_appearance_card.summary_label.toolTip(), "Tối Graphite")

    def test_theme_switching_preserves_tab_section_and_inputs(self) -> None:
        with TemporaryDirectory() as tmp:
            window = main_window_module.MainWindow(
                settings_store=SettingsStore(Path(tmp) / "missing.json"),
                admin_checker=lambda: True,
            )
        window.tabs.setCurrentIndex(2)
        window.live_config_panel.favorite_row_input.setValue(9)
        window.live_status_section.set_expanded(True)

        window.theme_combo.setCurrentIndex(window.theme_combo.findData("graphite_dark"))
        self._app.processEvents()

        self.assertEqual(window.tabs.currentIndex(), 2)
        self.assertEqual(window.live_config_panel.favorite_row_input.value(), 9)
        self.assertTrue(window.live_status_section.is_expanded)
        self.assertEqual(window.live_config.theme, "graphite_dark")

    def test_collapsible_live_sections_expand_and_collapse(self) -> None:
        with TemporaryDirectory() as tmp:
            window = main_window_module.MainWindow(
                settings_store=SettingsStore(Path(tmp) / "missing.json"),
                admin_checker=lambda: True,
            )

        self.assertTrue(window.live_status_section.is_expanded)
        self.assertFalse(window.live_buy_steps_section.is_expanded)
        window.live_status_section.set_expanded(True)
        window.live_buy_steps_section.set_expanded(True)

        self.assertTrue(window.live_status_section.is_expanded)
        self.assertTrue(window.live_buy_steps_section.is_expanded)
        self.assertFalse(hasattr(window, "live_safety_section"))

    def test_keep_visible_mode_does_not_minimize_before_process_start(self) -> None:
        actions: list[str] = []
        window = main_window_module.MainWindow(
            admin_checker=lambda: True,
            game_focus_helper=lambda _title: (
                actions.append("focus")
                or FocusWindowResult(True, hwnd=10, title="FC ONLINE", message="focused")
            ),
        )
        window.countdown_checkbox.setChecked(False)
        window.live_visibility_combo.setCurrentIndex(
            window.live_visibility_combo.findData("keep_visible")
        )
        window.showMinimized = lambda: actions.append("minimize")  # type: ignore[method-assign]
        window.process_runner.start = lambda *args, **kwargs: actions.append("start")  # type: ignore[method-assign]
        command = window.command_builder.monitor_test(window._collect_live_config())

        with patch.object(window, "_confirm_keep_visible_run", return_value=True):
            window._prepare_live_run(
                command,
                kind="monitor",
                arming_phrase="ARM BUY MONITOR TEST",
            )

        self.assertEqual(actions, ["focus", "start"])

    def test_visibility_ask_cancel_does_not_start_process(self) -> None:
        actions: list[str] = []
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.countdown_checkbox.setChecked(False)
        window.process_runner.start = lambda *args, **kwargs: actions.append("start")  # type: ignore[method-assign]
        command = window.command_builder.monitor_test(window._collect_live_config())

        with patch.object(window, "_choose_live_run_visibility", return_value=None):
            window._prepare_live_run(
                command,
                kind="monitor",
                arming_phrase="ARM BUY MONITOR TEST",
            )

        self.assertEqual(actions, [])

    def test_remember_visibility_choice_updates_setting(self) -> None:
        with TemporaryDirectory() as tmp:
            window = main_window_module.MainWindow(
                settings_store=SettingsStore(Path(tmp) / "settings.json"),
                admin_checker=lambda: True,
            )

            window._remember_live_visibility_choice("keep_visible")
            loaded = window.settings_store.load()

        self.assertEqual(window.live_visibility_combo.currentData(), "keep_visible")
        self.assertEqual(loaded.live_run_ui_visibility_mode, "keep_visible")
        self.assertTrue(loaded.remember_live_run_ui_visibility_choice)


    def test_hotkey_trigger_uses_emergency_stop_handler(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        window.emergency_hotkey_manager.trigger_for_test()

        log_text = window.live_log_panel.live_log.toPlainText()
        self.assertIn("EMERGENCY_HOTKEY_TRIGGERED", log_text)
        self.assertIn("EMERGENCY_STOP_NO_PROCESS_RUNNING", log_text)

    def test_hotkey_display_updates_with_language(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        window.apply_language("en")

        self.assertIn("Emergency Stop hotkey", window.hotkey_value_label.text())
        self.assertIn("Alt + S", window.hotkey_value_label.text())

    def test_language_defaults_to_vietnamese_and_switches_to_english(self) -> None:
        with TemporaryDirectory() as tmp:
            store = SettingsStore(Path(tmp) / "missing.json")
            window = main_window_module.MainWindow(
                settings_store=store,
                admin_checker=lambda: True,
            )
        self.assertEqual(window.tabs.tabText(0), "Chạy")
        window.language_combo.setCurrentIndex(window.language_combo.findData("en"))
        self._app.processEvents()
        self.assertEqual(window.tabs.tabText(0), "Run")
        self.assertEqual(window.live_control_panel.monitor_button.text(), "Monitor-Test")
        self.assertEqual(window.command_builder.monitor_test(window._collect_live_config()).arming_phrase,
                         "ARM BUY MONITOR TEST")

    def test_admin_badge_warning_and_live_buttons_when_not_elevated(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: False)
        window.apply_language("vi")
        self.assertIn("Bị chặn", window.admin_status_badge.text())
        self.assertFalse(window.admin_banner.isHidden())
        self.assertFalse(window.live_control_panel.monitor_button.isEnabled())
        self.assertTrue(window.live_control_panel.execute_button.isEnabled())
        self.assertTrue(window.benchmark_1920_button.isEnabled())
        self.assertTrue(window.inspect_geometry_button.isEnabled())

    def test_monitor_is_blocked_without_admin_and_logs_event(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: False)
        window._on_run_monitor()
        self.assertIn("ADMIN_REQUIRED_NOT_ELEVATED", window.live_log_panel.live_log.toPlainText())

    def test_execute_blocked_without_admin_shows_reason_in_log_and_status(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: False)
        window.live_control_panel.execute_ack_checkbox.setChecked(True)
        window.live_control_panel.submit_fast_skip_ack_checkbox.setChecked(True)
        with patch.object(window, "_show_execute_preflight_dialog", return_value=False), patch.object(
            window, "_show_user_warning"
        ):
            window._on_execute_buy()

        log_text = window.live_log_panel.live_log.toPlainText()
        self.assertIn("EXECUTE_PREFLIGHT_BLOCKED", log_text)
        self.assertIn("ADMIN_REQUIRED_NOT_ELEVATED", log_text)
        self.assertIn("ADMIN_REQUIRED_NOT_ELEVATED", window.live_status_panel.last_error_value.text())

    def test_execute_blocked_without_geometry_inspection_is_explained(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.profile_state.status = "validated"
        window.live_control_panel.execute_ack_checkbox.setChecked(True)
        window.live_control_panel.submit_fast_skip_ack_checkbox.setChecked(True)
        with patch.object(window, "_show_execute_preflight_dialog", return_value=True), patch.object(
            window, "_show_user_warning"
        ):
            continued = window._continue_smart_execute_after_inspect(LiveBuyUiConfig(allow_submit_buy=True))

        log_text = window.live_log_panel.live_log.toPlainText()
        self.assertFalse(continued)
        self.assertIn("GEOMETRY_NOT_INSPECTED", log_text)
        self.assertIn("GEOMETRY_NOT_INSPECTED", window.live_status_panel.last_error_value.text())

    def test_execute_builds_command_with_static_tokens_after_confirmation(self) -> None:
        captured: dict[str, object] = {}
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        window.profile_state = UiProfileState(
            profile_id="external",
            status="validated",
            physical_client="1920x1080",
            fixed_profile_path="configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json",
            digit_template_dir="configs/ocr_digit_templates/fc_online_1920x1080_physical/v1",
            last_inspect_time="2026-08-11T12:00:00+07:00",
            geometry_match_status="exact match",
        )
        window.live_control_panel.execute_ack_checkbox.setChecked(True)
        window.live_control_panel.submit_fast_skip_ack_checkbox.setChecked(True)
        with patch.object(window, "_show_execute_preflight_dialog", return_value=True), patch.object(
            window, "_confirm_execute_start", return_value=True
        ), patch.object(window, "_prepare_live_run") as prepare:
            self.assertTrue(
                window._continue_smart_execute_after_inspect(LiveBuyUiConfig(allow_submit_buy=True))
            )
            command = prepare.call_args.args[0]
            captured["command"] = command.as_list()
            captured["arming_phrase"] = prepare.call_args.kwargs["arming_phrase"]

        command = captured["command"]
        self.assertIn("--confirm-submit-token", command)
        self.assertIn("CONFIRM_SINGLE_BUY", command)
        self.assertIn("--trusted-max-price-click-token", command)
        self.assertIn("TRUST_BUY_MAX_PRICE_CLICK", command)
        self.assertEqual(captured["arming_phrase"], "ARM SINGLE BUY")

    def test_monitor_confirmation_authorizes_monitor_arming_only(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        command = window.command_builder.monitor_test(window._collect_live_config())
        with patch.object(
            main_window_module.QMessageBox,
            "question",
            return_value=main_window_module.QMessageBox.StandardButton.Yes,
        ), patch.object(window, "_prepare_live_run") as prepare:
            window._request_armed_start(command, warning="monitor warning", kind="monitor")

        self.assertEqual(prepare.call_args.kwargs["arming_phrase"], "ARM BUY MONITOR TEST")
        self.assertIn("MONITOR_TEST_ARMING_CONFIRMED_BY_UI", window.live_log_panel.live_log.toPlainText())

    def test_restart_as_admin_receives_only_safe_language_argument(self) -> None:
        calls: list[tuple[Path, list[str], Path]] = []
        with TemporaryDirectory() as tmp:
            window = main_window_module.MainWindow(
                settings_store=SettingsStore(Path(tmp) / "settings.json"),
                admin_checker=lambda: False,
                admin_relauncher=lambda script, args, cwd: calls.append((script, args, cwd)) or True,
            )
            window._on_restart_as_admin()
        self.assertEqual(calls[0][1], ["--language", "vi"])
        self.assertNotIn("CONFIRM", " ".join(calls[0][1]))

    def test_live_preparation_minimizes_and_focuses_before_process_start(self) -> None:
        actions: list[str] = []
        window = main_window_module.MainWindow(
            admin_checker=lambda: True,
            game_focus_helper=lambda _title: (
                actions.append("focus")
                or FocusWindowResult(True, hwnd=10, title="FC ONLINE", message="focused")
            ),
        )
        window.countdown_checkbox.setChecked(False)
        window.live_visibility_combo.setCurrentIndex(
            window.live_visibility_combo.findData("minimize_before_run")
        )
        window.focus_game_checkbox.setChecked(True)
        window.showMinimized = lambda: actions.append("minimize")  # type: ignore[method-assign]
        window.process_runner.start = lambda *args, **kwargs: actions.append("start")  # type: ignore[method-assign]
        config = window._collect_live_config()
        command = window.command_builder.monitor_test(config)
        with patch.object(main_window_module.QMessageBox, "information"):
            window._prepare_live_run(
                command,
                kind="monitor",
                arming_phrase="ARM BUY MONITOR TEST",
            )
        self.assertEqual(actions, ["minimize", "focus", "start"])


if __name__ == "__main__":
    unittest.main()
