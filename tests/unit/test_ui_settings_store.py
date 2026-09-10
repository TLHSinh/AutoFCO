from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fc_auto.ui.live_buy_models import LiveBuyUiConfig
from fc_auto.ui.settings_store import SettingsStore


class UiSettingsStoreTests(unittest.TestCase):
    def test_missing_file_loads_safe_defaults(self) -> None:
        with TemporaryDirectory() as tmp:
            config = SettingsStore(Path(tmp) / "missing.json").load()
        self.assertEqual(config.fixed_profile, "auto")
        self.assertEqual(config.live_run_ui_visibility_mode, "ask_each_time")
        self.assertEqual(config.theme, "soft_light")
        self.assertEqual(config.emergency_stop_hotkey, "Alt+S")
        self.assertTrue(config.enable_global_emergency_hotkey)
        self.assertFalse(config.allow_submit_buy)
        self.assertEqual(config.confirm_submit_token, "")

    def test_save_load_round_trip_excludes_arming_and_tokens(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            store = SettingsStore(path)
            config = LiveBuyUiConfig(
                favorite_row_index=7,
                language="en",
                theme="graphite_dark",
                live_run_ui_visibility_mode="keep_visible",
                remember_live_run_ui_visibility_choice=True,
                countdown_seconds=5,
                emergency_stop_hotkey="Ctrl+Alt+S",
                enable_global_emergency_hotkey=False,
                speed_preset="speed_3",
                after_open_click_ms=50,
                after_cancel_click_ms=80,
                order_row_ocr_retry_delay_ms=50,
                confirm_submit_token="CONFIRM_SINGLE_BUY",
                trusted_max_price_click_token="TRUST_BUY_MAX_PRICE_CLICK",
                allow_submit_buy=True,
            )
            store.save(config)
            payload = json.loads(path.read_text(encoding="utf-8"))
            loaded = store.load()
        self.assertEqual(loaded.favorite_row_index, 7)
        self.assertEqual(loaded.language, "en")
        self.assertEqual(loaded.theme, "graphite_dark")
        self.assertEqual(loaded.live_run_ui_visibility_mode, "keep_visible")
        self.assertTrue(loaded.remember_live_run_ui_visibility_choice)
        self.assertEqual(loaded.emergency_stop_hotkey, "Ctrl+Alt+S")
        self.assertFalse(loaded.enable_global_emergency_hotkey)
        self.assertEqual(loaded.countdown_seconds, 5)
        self.assertEqual(loaded.speed_preset, "speed_3")
        self.assertNotIn("confirm_submit_token", payload)
        self.assertNotIn("trusted_max_price_click_token", payload)
        self.assertNotIn("arming", " ".join(payload).lower())
        self.assertFalse(loaded.allow_submit_buy)

    def test_unknown_secret_keys_are_removed_on_load(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text('{"favorite_row_index":4,"arming_phrase":"ARM SINGLE BUY"}', encoding="utf-8")
            loaded = SettingsStore(path).load()
        self.assertEqual(loaded.favorite_row_index, 4)

    def test_legacy_minimize_setting_migrates_to_visibility_mode(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text('{"minimize_ui_before_live_run": true}', encoding="utf-8")
            loaded = SettingsStore(path).load()
        self.assertEqual(loaded.live_run_ui_visibility_mode, "minimize_before_run")

    def test_legacy_settings_infer_speed_preset_without_overwriting_timings(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(
                '{"after_open_click_ms":250,"after_cancel_click_ms":150,'
                '"order_row_ocr_retry_delay_ms":50}',
                encoding="utf-8",
            )
            loaded = SettingsStore(path).load()

        self.assertEqual(loaded.speed_preset, "speed_2")
        self.assertEqual(loaded.after_open_click_ms, 250)

    def test_legacy_light_and_dark_theme_values_migrate(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text('{"theme":"light"}', encoding="utf-8")
            loaded_light = SettingsStore(path).load()
            path.write_text('{"theme":"dark"}', encoding="utf-8")
            loaded_dark = SettingsStore(path).load()

        self.assertEqual(loaded_light.theme, "soft_light")
        self.assertEqual(loaded_dark.theme, "graphite_dark")

    def test_invalid_theme_falls_back_safely(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text('{"theme":"unexpected"}', encoding="utf-8")
            loaded = SettingsStore(path).load()

        self.assertEqual(loaded.theme, "soft_light")


if __name__ == "__main__":
    unittest.main()
