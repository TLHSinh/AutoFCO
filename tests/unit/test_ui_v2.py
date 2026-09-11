from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.ui import main_window as main_window_module
from fc_auto.ui.live_buy_models import LiveBuyUiConfig
from fc_auto.ui.settings_store import SettingsStore
from fc_auto.ui.views.run_tab import DEFAULT_CARD_STATE, RUN_CARD_ORDER


PYSIDE_AVAILABLE = main_window_module.PYSIDE_AVAILABLE

if PYSIDE_AVAILABLE:
    from PySide6.QtWidgets import QApplication


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class UiV2Tests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def make_window(self, *, config: LiveBuyUiConfig | None = None):
        self._temp_dir = TemporaryDirectory()
        self.addCleanup(self._temp_dir.cleanup)
        store = SettingsStore(Path(self._temp_dir.name) / "settings.json")
        if config is not None:
            store.save(config)
        return main_window_module.MainWindow(
            settings_store=store,
            admin_checker=lambda: True,
        )

    def test_run_has_new_workspace_cards_in_required_order(self) -> None:
        window = self.make_window()

        self.assertEqual(tuple(window.run_sections), RUN_CARD_ORDER)
        self.assertEqual(len(window.run_sections), 8)
        self.assertEqual(RUN_CARD_ORDER[:3], ("buy_setup", "quick_start", "execute_safety"))

    def test_every_run_card_can_be_collapsed(self) -> None:
        window = self.make_window()

        window.run_view.expand_all()
        window.run_view.collapse_all()

        self.assertTrue(all(not card.is_expanded for card in window.run_sections.values()))
        self.assertTrue(all(card.content.isHidden() for card in window.run_sections.values()))

    def test_every_run_card_has_a_collapsed_summary(self) -> None:
        window = self.make_window()
        window.run_view.refresh_summaries()

        summaries = {
            key: card.summary_label.toolTip() for key, card in window.run_sections.items()
        }

        self.assertEqual(set(summaries), set(RUN_CARD_ORDER))
        self.assertTrue(all(value.strip() for value in summaries.values()))

    def test_run_has_no_permanent_content_strip_or_safety_card(self) -> None:
        window = self.make_window()

        self.assertFalse(hasattr(window, "critical_safety_strip"))
        self.assertFalse(hasattr(window, "live_safety_section"))
        self.assertNotIn("live_safety", window.run_sections)
        self.assertNotIn("safety_details", window.run_sections)

    def test_basic_layout_opens_quick_start_execute_safety_and_buy_setup(self) -> None:
        window = self.make_window()

        window.run_view.expand_all()
        window.run_view.basic_layout()

        expanded = {key for key, card in window.run_sections.items() if card.is_expanded}
        self.assertEqual(
            expanded,
            {"buy_setup", "quick_start", "execute_safety", "live_status", "logs_output"},
        )

    def test_reset_layout_restores_recommended_defaults(self) -> None:
        window = self.make_window()

        window.run_view.expand_all()
        window.run_view.reset_layout()

        self.assertEqual(window.run_view.state(), DEFAULT_CARD_STATE)

    def test_saved_v2_section_state_is_restored(self) -> None:
        config = LiveBuyUiConfig(
            run_section_states={key: key == "live_status" for key in RUN_CARD_ORDER}
        )
        window = self.make_window(config=config)

        expanded = {key for key, card in window.run_sections.items() if card.is_expanded}
        self.assertEqual(expanded, {"live_status"})

    def test_old_section_state_keys_migrate_to_v2(self) -> None:
        config = LiveBuyUiConfig.from_dict(
            {
                "advanced_sections_expanded": {
                    "quick_controls": False,
                    "basic_buy_setup": True,
                    "timeout_recovery": True,
                    "command_preview": True,
                }
            }
        )

        self.assertEqual(
            config.run_section_states,
            {
                "quick_start": False,
                "buy_setup": True,
                "recovery": True,
                "command_details": True,
            },
        )

    def test_responsive_modes_reflow_at_all_breakpoints(self) -> None:
        window = self.make_window()

        expected = ((300, "ultra_compact"), (360, "compact"), (520, "comfortable"), (800, "wide"))
        for width, mode in expected:
            window._reflow_run_layout(width)
            self.assertEqual(window.run_view._mode, mode)

    def test_buy_presets_reflow_without_crowding_across_breakpoints(self) -> None:
        window = self.make_window()
        grid = window.run_view.quick_window_grid.layout_grid
        third = window.live_config_panel.current_minute_20_button

        window.run_view.reflow(300)
        self.assertIs(grid.itemAtPosition(1, 0).widget(), third)
        window.run_view.reflow(420)
        self.assertIs(grid.itemAtPosition(1, 0).widget(), third)
        window.run_view.reflow(520)
        self.assertIs(grid.itemAtPosition(0, 2).widget(), third)
        window.run_view.reflow(760)
        self.assertIs(grid.itemAtPosition(0, 2).widget(), third)

    def test_operational_button_grids_use_compact_columns(self) -> None:
        window = self.make_window()

        window.run_view.reflow(360)
        self.assertIs(
            window.run_view.setup_grid.layout_grid.itemAtPosition(1, 0).widget(),
            window.run_focus_game_button,
        )
        window.run_view.reflow(520)
        self.assertIs(
            window.run_view.setup_grid.layout_grid.itemAtPosition(0, 2).widget(),
            window.run_focus_game_button,
        )
        window.run_view.reflow(760)
        self.assertIs(
            window.run_view.setup_grid.layout_grid.itemAtPosition(0, 2).widget(),
            window.run_focus_game_button,
        )

    def test_narrow_run_workspace_prioritizes_actions_and_keeps_forms_compact(self) -> None:
        window = self.make_window()
        window.run_view.reflow(300)

        self.assertIs(
            window.run_view.workspace_grid.itemAtPosition(0, 0).widget(),
            window.run_sections["quick_start"],
        )
        self.assertIs(
            window.run_view.workspace_grid.itemAtPosition(1, 0).widget(),
            window.run_sections["buy_setup"],
        )
        form = window.run_view.buy_form.layout_grid
        first_item = window.run_view.buy_form.items[0]
        self.assertIs(form.itemAtPosition(0, 0).widget(), first_item.label)
        self.assertIs(form.itemAtPosition(0, 1).widget(), first_item.field)
        self.assertTrue(window.run_view.context_grid.isHidden())

    def test_comfortable_run_form_uses_two_label_field_pairs_per_row(self) -> None:
        window = self.make_window()
        window.run_view.reflow(620)

        form = window.run_view.buy_form.layout_grid
        second_item = window.run_view.buy_form.items[1]
        self.assertIs(form.itemAtPosition(0, 2).widget(), second_item.label)
        self.assertIs(form.itemAtPosition(0, 3).widget(), second_item.field)

    def test_compact_tab_bar_shows_all_tabs_without_scroll_buttons(self) -> None:
        window = self.make_window()
        window._apply_tab_labels_for_width(300)

        self.assertTrue(window.tabs.tabBar().expanding())
        self.assertFalse(window.tabs.tabBar().usesScrollButtons())
        self.assertEqual(window.tabs.count(), 5)

    def test_all_operational_tabs_reflow_one_two_three_columns(self) -> None:
        window = self.make_window()
        grids = (
            window.diagnostics_quick_grid,
            window.calibration_panel.capture_grid,
            window.live_log_panel.primary_actions_grid,
        )

        for grid in grids:
            with self.subTest(grid=type(grid.parent()).__name__):
                third = grid.widgets[2]
                grid.reflow(1)
                self.assertIs(grid.layout_grid.itemAtPosition(2, 0).widget(), third)
                grid.reflow(2)
                self.assertIs(grid.layout_grid.itemAtPosition(1, 0).widget(), third)
                grid.reflow(3)
                self.assertIs(grid.layout_grid.itemAtPosition(0, 2).widget(), third)

    def test_minimum_geometry_supports_small_desktop_panel(self) -> None:
        window = self.make_window()

        self.assertLessEqual(window.minimumWidth(), 300)
        self.assertLessEqual(window.minimumHeight(), 400)
        self.assertTrue(window.run_view.widgetResizable())

    def test_long_profile_id_is_tooltip_not_wide_visible_text(self) -> None:
        window = self.make_window()
        window.profile_state.profile_id = "fc_online_1600x900_physical_laptop_scale125"
        window.profile_state.canonical_physical_client = "1600x900"
        window._render_profile_state()

        label = window.run_view.environment_values["profile"]
        self.assertEqual(label.text(), "1600×900 Laptop")
        self.assertEqual(label.toolTip(), window.profile_state.profile_id)

    def test_uninspected_environment_uses_friendly_text(self) -> None:
        window = self.make_window()
        window.apply_language("vi")

        window.run_view.update_environment()

        self.assertEqual(
            window.run_view.environment_values["profile"].text(),
            "Chưa kiểm tra profile",
        )
        self.assertNotIn("unknown", window.run_view.environment_values["profile"].text())

    def test_quick_start_has_environment_run_process_hierarchy(self) -> None:
        window = self.make_window()
        window.apply_language("en")

        self.assertEqual(
            [label.text() for label in window.run_view.quick_group_labels],
            ["Environment", "Run", "Process"],
        )
        self.assertEqual(window.live_control_panel.monitor_button.objectName(), "primaryButton")
        self.assertEqual(window.live_control_panel.execute_button.objectName(), "dangerButton")
        self.assertEqual(
            window.live_control_panel.emergency_stop_live_button.objectName(),
            "emergencyButton",
        )

    def test_run_top_bar_places_layout_menu_left_and_runtime_indicator_right(self) -> None:
        window = self.make_window()
        window.apply_language("en")

        header = window.run_view.layout_root.itemAt(0).widget()
        top_row = header.layout().itemAt(0).layout()

        self.assertIs(top_row.itemAt(0).widget(), window.run_view.layout_menu_button)
        self.assertIs(top_row.itemAt(3).widget(), window.run_view.runtime_indicator_label)
        self.assertEqual(window.run_view.layout_menu_button.text(), "Layout ▾")
        self.assertNotEqual(window.run_view.layout_menu_button.text(), "...")
        self.assertEqual(window.run_view.runtime_indicator_label.text(), "Idle")

        window.apply_language("vi")
        self.assertEqual(window.run_view.layout_menu_button.text(), "Bố cục ▾")
        self.assertEqual(window.run_view.runtime_indicator_label.text(), "Sẵn sàng")

    def test_next_action_is_guidance_not_a_new_control(self) -> None:
        window = self.make_window()
        window.apply_language("vi")

        self.assertIn("Kiểm tra profile", window.run_view.next_action_label.text())
        self.assertFalse(window.run_view.next_action_label.focusPolicy())

    def test_acknowledgements_include_explicit_text_state(self) -> None:
        window = self.make_window()
        checkbox = window.live_control_panel.execute_ack_checkbox
        label = window.run_view.ack_state_labels[checkbox]

        checkbox.setChecked(False)
        self.assertIn("Chưa", label.text())
        checkbox.setChecked(True)
        self.assertIn("Đã", label.text())

    def test_live_status_shows_friendly_state_and_keeps_raw_event_in_tooltip(self) -> None:
        window = self.make_window()
        window.apply_language("vi")
        window.live_status_panel.workflow_state_value.setText("MONITORING_STARTED")

        window.run_view.update_live_status_summary()

        value = window.run_view.live_status_values["workflow"]
        self.assertEqual(value.text(), "Đang theo dõi giá")
        self.assertEqual(value.toolTip(), "MONITORING_STARTED")

    def test_advanced_run_labels_translate_without_changing_values(self) -> None:
        window = self.make_window()
        value = window.live_config_panel.after_open_input.value()

        window.apply_language("vi")
        self.assertEqual(
            window.live_config_panel.timing_labels["after_open_input"].text(),
            "Độ trễ sau khi mở BUY  ⓘ",
        )
        self.assertEqual(window.live_config_panel.after_open_input.value(), value)
        window.apply_language("en")
        self.assertEqual(
            window.live_config_panel.timing_labels["after_open_input"].text(),
            "Delay After Opening BUY  ⓘ",
        )

    def test_card_headers_and_basic_fields_have_accessible_names(self) -> None:
        window = self.make_window()

        self.assertTrue(window.run_sections["quick_start"].toggle_button.accessibleName())
        self.assertTrue(window.live_config_panel.favorite_row_input.accessibleName())
        self.assertTrue(window.live_control_panel.execute_ack_checkbox.accessibleName())

    def test_command_preview_is_collapsed_and_does_not_force_width(self) -> None:
        window = self.make_window()

        self.assertFalse(window.command_preview_section.is_expanded)
        self.assertTrue(window.run_command_preview.isHidden())
        self.assertLessEqual(window.run_command_preview.minimumWidth(), 10)

    def test_alt_s_remains_active_after_all_cards_collapse(self) -> None:
        window = self.make_window()
        window.run_view.collapse_all()

        window.emergency_hotkey_manager.trigger_for_test()

        self.assertIn("EMERGENCY_HOTKEY_TRIGGERED", window.live_log_panel.live_log.toPlainText())
        self.assertIn("EMERGENCY_STOP_NO_PROCESS_RUNNING", window.live_log_panel.live_log.toPlainText())

    def test_monitor_command_has_no_submit_tokens(self) -> None:
        window = self.make_window()

        command = window.command_builder.monitor_test(window._collect_live_config()).as_list()
        joined = " ".join(command)
        self.assertNotIn("CONFIRM_SINGLE_BUY", joined)
        self.assertNotIn("TRUST_BUY_MAX_PRICE_CLICK", joined)
        self.assertNotIn("--allow-submit-buy", command)

    def test_execute_policy_still_uses_static_tokens(self) -> None:
        window = self.make_window()
        config = window._collect_live_config()
        config.allow_submit_buy = True
        config.confirm_submit_token = "CONFIRM_SINGLE_BUY"
        config.trusted_max_price_click_token = "TRUST_BUY_MAX_PRICE_CLICK"

        joined = " ".join(window.command_builder.execute_buy(config).as_list())

        self.assertIn("CONFIRM_SINGLE_BUY", joined)
        self.assertIn("TRUST_BUY_MAX_PRICE_CLICK", joined)


if __name__ == "__main__":
    unittest.main()
