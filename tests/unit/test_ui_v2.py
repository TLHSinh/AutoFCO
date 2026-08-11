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

    def test_run_has_exactly_thirteen_v2_cards_in_required_order(self) -> None:
        window = self.make_window()

        self.assertEqual(tuple(window.run_sections), RUN_CARD_ORDER)
        self.assertEqual(len(window.run_sections), 13)

    def test_every_run_card_can_be_collapsed(self) -> None:
        window = self.make_window()

        window.run_view.expand_all()
        window.run_view.collapse_all()

        self.assertTrue(all(not card.is_expanded for card in window.run_sections.values()))
        self.assertTrue(all(card.content.isHidden() for card in window.run_sections.values()))

    def test_run_has_no_permanent_content_strip_or_safety_card(self) -> None:
        window = self.make_window()

        self.assertFalse(hasattr(window, "critical_safety_strip"))
        self.assertFalse(hasattr(window, "live_safety_section"))
        self.assertNotIn("live_safety", window.run_sections)
        self.assertNotIn("safety_details", window.run_sections)

    def test_basic_layout_opens_only_quick_start_and_buy_setup(self) -> None:
        window = self.make_window()

        window.run_view.expand_all()
        window.run_view.basic_layout()

        expanded = {key for key, card in window.run_sections.items() if card.is_expanded}
        self.assertEqual(expanded, {"quick_start", "buy_setup"})

    def test_reset_layout_restores_recommended_defaults(self) -> None:
        window = self.make_window()

        window.run_view.expand_all()
        window.run_view.reset_layout()

        self.assertEqual(window.run_view.state(), DEFAULT_CARD_STATE)

    def test_saved_v2_section_state_is_restored(self) -> None:
        config = LiveBuyUiConfig(
            run_section_states={key: key == "environment" for key in RUN_CARD_ORDER}
        )
        window = self.make_window(config=config)

        expanded = {key for key, card in window.run_sections.items() if card.is_expanded}
        self.assertEqual(expanded, {"environment"})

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
        self.assertEqual(label.text(), "1600x900 laptop")
        self.assertEqual(label.toolTip(), window.profile_state.profile_id)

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
