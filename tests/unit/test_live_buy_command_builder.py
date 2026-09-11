from __future__ import annotations

from datetime import datetime, timezone
import unittest

from fc_auto.ui.live_buy_command_builder import LiveBuyCommandBuilder
from fc_auto.ui.live_buy_models import (
    LiveBuyUiConfig,
    apply_buy_speed_preset,
    apply_workflow_defaults,
)


class LiveBuyCommandBuilderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.builder = LiveBuyCommandBuilder(
            now_factory=lambda: datetime(2026, 8, 11, 12, 34, 56, tzinfo=timezone.utc)
        )

    def test_normalize_command_contains_stable_logical_geometry(self) -> None:
        command = self.builder.normalize_window(LiveBuyUiConfig()).as_list()
        self.assertEqual(command[0], "scripts/check_game_window.py")
        self.assertIn("--normalize-window", command)
        self.assertEqual(command[command.index("--desired-client-width") + 1], "1280")
        self.assertEqual(command[command.index("--desired-client-height") + 1], "720")

    def test_inspect_command_contains_registry(self) -> None:
        command = self.builder.inspect_geometry(LiveBuyUiConfig()).as_list()
        self.assertIn("--profile-registry", command)
        self.assertIn("configs/fixed_profiles/profile_registry.json", command)

    def test_benchmark_profiles_use_expected_paths_and_threshold(self) -> None:
        external = self.builder.benchmark_ocr("1920x1080").as_list()
        laptop = self.builder.benchmark_ocr("1600x900").as_list()
        self.assertIn("fc_online_1920x1080_physical/v1", " ".join(external))
        self.assertEqual(external[external.index("--min-confidence") + 1], "0.65")
        self.assertIn("fc_online_1600x900_physical/v1", " ".join(laptop))
        self.assertTrue(any(value.endswith("labels.csv") for value in laptop))
        self.assertEqual(laptop[laptop.index("--min-confidence") + 1], "0.50")

    def test_sell_benchmark_uses_sell_target_and_dataset(self) -> None:
        command = self.builder.benchmark_ocr("1920x1080", workflow="sell").as_list()
        self.assertEqual(command[command.index("--target-id") + 1], "sell.min_price")
        self.assertIn("/sell.min_price", " ".join(command))
        self.assertIn("benchmark_sell_min_price", " ".join(command))

    def test_monitor_is_non_submit_and_diagnostic_flag_is_explicit(self) -> None:
        normal = self.builder.monitor_test(LiveBuyUiConfig()).as_list()
        diagnostic = self.builder.monitor_test(
            LiveBuyUiConfig(), allow_unvalidated_diagnostic=True
        ).as_list()
        for forbidden in ("--allow-submit-buy", "--confirm-submit-token", "--trusted-max-price-click-token"):
            self.assertNotIn(forbidden, normal)
        self.assertNotIn("--allow-unvalidated-profile-diagnostic", normal)
        self.assertIn("--allow-unvalidated-profile-diagnostic", diagnostic)

    def test_execute_has_all_cli_submit_gates_and_auto_profile(self) -> None:
        config = LiveBuyUiConfig(allow_submit_buy=True)
        command = self.builder.execute_buy(config).as_list()
        for required in (
            "--allow-submit-buy",
            "--confirm-submit-token",
            "CONFIRM_SINGLE_BUY",
            "--trusted-max-price-click-token",
            "TRUST_BUY_MAX_PRICE_CLICK",
            "--submit-fast-skip-confirm-button-ready",
            "--allow-submit-fast-readiness-skip-under-50ms",
        ):
            self.assertIn(required, command)
        self.assertEqual(command[command.index("--fixed-profile") + 1], "auto")
        self.assertEqual(command[command.index("--digit-template-template-dir") + 1], "auto")
        self.assertNotIn("--allow-unvalidated-profile-diagnostic", command)
        self.assertTrue(all(isinstance(item, str) for item in command))

    def test_execute_speed_presets_emit_exact_existing_timing_flags(self) -> None:
        expected = {
            "speed_1": ("500", "200", "100"),
            "speed_2": ("250", "150", "50"),
            "speed_3": ("50", "80", "50"),
        }
        for preset_id, values in expected.items():
            with self.subTest(preset_id=preset_id):
                config = apply_buy_speed_preset(
                    LiveBuyUiConfig(allow_submit_buy=True),
                    preset_id,
                )
                command = self.builder.execute_buy(config).as_list()
                actual = (
                    command[command.index("--after-open-click-ms") + 1],
                    command[command.index("--after-cancel-click-ms") + 1],
                    command[command.index("--order-row-ocr-retry-delay-ms") + 1],
                )
                self.assertEqual(actual, values)

    def test_execute_injects_static_tokens_without_user_token_input(self) -> None:
        config = LiveBuyUiConfig(
            allow_submit_buy=True,
            confirm_submit_token="WRONG",
            trusted_max_price_click_token="WRONG",
        )
        command = self.builder.execute_buy(config).as_list()

        self.assertEqual(command[command.index("--confirm-submit-token") + 1], "CONFIRM_SINGLE_BUY")
        self.assertEqual(
            command[command.index("--trusted-max-price-click-token") + 1],
            "TRUST_BUY_MAX_PRICE_CLICK",
        )

    def test_execute_rejects_missing_submit_acknowledgement(self) -> None:
        with self.assertRaisesRegex(ValueError, "submission acknowledgement"):
            self.builder.execute_buy(LiveBuyUiConfig())

    def test_sell_execute_uses_independent_script_tokens_timings_and_logs(self) -> None:
        config = apply_workflow_defaults(LiveBuyUiConfig(), "sell")
        config.allow_submit_sell = True

        built = self.builder.execute(config)
        command = built.as_list()

        self.assertEqual(command[0], "scripts/run_live_sell_workflow.py")
        self.assertIn("--allow-submit-sell", command)
        self.assertIn("CONFIRM_SINGLE_SELL", command)
        self.assertIn("--trusted-min-price-click-token", command)
        self.assertIn("TRUST_SELL_MIN_PRICE_CLICK", command)
        self.assertNotIn("CONFIRM_SINGLE_BUY", command)
        self.assertEqual(command[command.index("--reset-ratio-min") + 1], "0.6")
        self.assertEqual(command[command.index("--after-min-price-click-ms") + 1], "150")
        self.assertEqual(command[command.index("--order-row-ocr-retry-limit") + 1], "5")
        self.assertIn("--submit-fast-after-min-price-click-ms", command)
        self.assertNotIn("--submit-fast-skip-confirm-button-ready", command)
        self.assertEqual(built.arming_phrase, "ARM SINGLE SELL")
        self.assertIn("ui_sell_execute", str(built.run_paths.event_log))

    def test_sell_monitor_has_observability_but_no_submit_authority(self) -> None:
        config = apply_workflow_defaults(LiveBuyUiConfig(), "sell")

        built = self.builder.monitor_test(config)
        command = built.as_list()

        self.assertEqual(command[0], "scripts/run_live_sell_workflow.py")
        self.assertEqual(built.arming_phrase, "ARM SELL MONITOR TEST")
        self.assertIn("--price-read-log-file", command)
        self.assertIn("--output-json", command)
        self.assertIn("--include-failed-price-reads", command)
        self.assertNotIn("--allow-submit-sell", command)
        self.assertNotIn("--confirm-submit-token", command)

    def test_capture_uses_concrete_profile_and_never_builds_click_command(self) -> None:
        command = self.builder.capture_regions(
            LiveBuyUiConfig(),
            fixed_profile_path="configs/fixed_profiles/example.fixed.json",
            page="buy",
        ).as_list()
        self.assertEqual(command[0], "scripts/capture_fixed_profile_regions.py")
        self.assertIn("--save-crops", command)
        self.assertNotIn("run_live_buy_workflow.py", " ".join(command))

    def test_sell_capture_uses_sell_modal_targets_and_no_live_workflow(self) -> None:
        command = self.builder.capture_regions(
            LiveBuyUiConfig(),
            fixed_profile_path="configs/fixed_profiles/example.fixed.json",
            page="sell",
        ).as_list()

        targets = command[command.index("--targets") + 1]
        self.assertIn("sell.min_price", targets)
        self.assertIn("sell.order_table_first_row", targets)
        self.assertIn("sell.confirm_button", targets)
        self.assertNotIn("buy.max_price", targets)
        self.assertNotIn("run_live_sell_workflow.py", " ".join(command))

    def test_favorite_capture_includes_buy_and_sell_open_buttons(self) -> None:
        command = self.builder.capture_regions(
            LiveBuyUiConfig(),
            fixed_profile_path="configs/fixed_profiles/example.fixed.json",
            page="favorite",
        ).as_list()

        targets = command[command.index("--targets") + 1]
        self.assertIn("favorite.buy_open_button", targets)
        self.assertIn("favorite.sell_open_button", targets)


if __name__ == "__main__":
    unittest.main()
