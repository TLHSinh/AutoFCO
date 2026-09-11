from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import unittest

from fc_auto.ocr.digit_template_recognizer import load_benchmark_labels

from scripts import run_live_sell_workflow as script


ROOT = Path(__file__).resolve().parents[2]


class RunLiveSellWorkflowScriptTests(unittest.TestCase):
    def test_dry_run_info_does_not_build_or_inspect(self) -> None:
        output: list[str] = []

        def forbidden_builder(*args, **kwargs):
            raise AssertionError("builder must not run")

        code = script.main(["--dry-run-info"], output=output.append, workflow_builder=forbidden_builder)
        self.assertEqual(code, 0)
        self.assertTrue(any("no window inspection" in line.lower() for line in output))

    def test_parser_defaults_to_sell_digit_template_and_quantity_three(self) -> None:
        args = script.build_parser().parse_args([])
        self.assertEqual(args.workflow, "sell")
        self.assertEqual(args.max_price_ocr_source, "digit-template")
        self.assertEqual(args.success_quantity_less_than, 3)
        self.assertFalse(args.allow_submit_sell)
        self.assertIsNone(args.trusted_min_price_click_token)

    def test_sell_timing_aliases_map_to_shared_timing_destinations(self) -> None:
        args = script.build_parser().parse_args(
            ["--after-min-price-click-ms", "25", "--submit-fast-after-min-price-click-ms", "20"]
        )
        self.assertEqual(args.after_max_price_click_ms, 25)
        self.assertEqual(args.submit_fast_after_max_price_click_ms, 20)

    def test_monitor_rejects_sell_submit_flags_before_builder(self) -> None:
        output: list[str] = []
        code = script.main(
            [
                "--mode", "monitor-test",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-sell",
                "--reset-ratio-min", "0.5",
                "--reset-ratio-max", "1.5",
            ],
            input_func=lambda prompt: "ARM SELL MONITOR TEST",
            output=output.append,
        )
        self.assertEqual(code, 2)
        self.assertTrue(any("non-submit" in line for line in output))

    def test_execute_requires_independent_sell_tokens(self) -> None:
        output: list[str] = []
        code = script.main(
            [
                "--mode", "execute",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-sell",
                "--confirm-submit-token", "CONFIRM_SINGLE_BUY",
                "--trusted-min-price-click-token", "TRUST_SELL_MIN_PRICE_CLICK",
                "--reset-ratio-min", "0.5",
                "--reset-ratio-max", "1.5",
            ],
            output=output.append,
        )
        self.assertEqual(code, 2)
        self.assertTrue(any("CONFIRM_SINGLE_SELL" in line for line in output))

    def test_buy_submit_flags_are_rejected(self) -> None:
        output: list[str] = []
        code = script.main(
            [
                "--mode", "monitor-test",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-buy",
                "--reset-ratio-min", "0.5",
                "--reset-ratio-max", "1.5",
            ],
            output=output.append,
        )
        self.assertEqual(code, 2)
        self.assertTrue(any("BUY submit gates" in line for line in output))

    def test_unused_buy_price_input_options_are_rejected(self) -> None:
        output: list[str] = []
        code = script.main(
            [
                "--mode", "monitor-test",
                "--verify-window",
                "--enable-real-actions",
                "--price-input-poll-ms", "10",
                "--reset-ratio-min", "0.5",
                "--reset-ratio-max", "1.5",
            ],
            output=output.append,
        )
        self.assertEqual(code, 2)
        self.assertTrue(any("does not use" in line for line in output))

    def test_sell_price_read_journal_options_are_supported(self) -> None:
        args = script.build_parser().parse_args(
            [
                "--price-read-console",
                "--price-read-log-file", "exports/logs/sell_price_reads.log",
                "--include-failed-price-reads",
            ]
        )
        self.assertTrue(args.price_read_console)
        self.assertEqual(args.price_read_log_file, Path("exports/logs/sell_price_reads.log"))
        self.assertTrue(args.include_failed_price_reads)
        self.assertNotIn("--price-read-console", script._UNSUPPORTED_INHERITED_OPTIONS)

    def test_registry_validates_only_reviewed_1920_sell_capability(self) -> None:
        registry = ROOT / "configs/fixed_profiles/profile_registry.json"
        self.assertEqual(
            script._favorite_sell_capability_status(
                registry,
                "fc_online_1920x1080_physical_external_scale150",
            ),
            "validated",
        )
        self.assertEqual(
            script._favorite_sell_capability_status(
                registry,
                "fc_online_1600x900_physical_laptop_scale125",
            ),
            "unvalidated",
        )

    def test_sell_runtime_uses_dedicated_min_price_template_target(self) -> None:
        args = SimpleNamespace(
            digit_template_min_margin=0.06,
            digit_template_strict_min_margin=0.08,
            digit_template_shadow=False,
            digit_template_log_file=None,
            digit_template_save_debug_failures=False,
        )
        config = script._build_sell_digit_template_config(
            args,
            template_dir=Path("configs/ocr_digit_templates/fc_online_1600x900_physical/v1"),
            confidence=0.5,
            thresholds={"sell.min_price": 0.5},
        )

        self.assertEqual(config.target_id, "sell.min_price")
        self.assertEqual(config.template_target_id, "sell.min_price")
        self.assertEqual(config.min_score, 0.5)
        self.assertEqual(config.min_margin, 0.0)

    def test_dedicated_sell_benchmark_labels_are_strict_integers(self) -> None:
        roots = (
            "fc_online_1600x900_physical",
            "fc_online_1920x1080_physical",
        )
        for profile in roots:
            with self.subTest(profile=profile):
                labels_path = (
                    ROOT
                    / "exports/ocr_digit_validation"
                    / profile
                    / "v1/sell.min_price/labels.csv"
                )
                labels = load_benchmark_labels(labels_path, target_id="sell.min_price")
                self.assertGreater(len(labels), 0)
                self.assertTrue(all(isinstance(label.expected_base_value, int) for label in labels))

    def test_registry_defines_sell_min_price_confidence_for_both_profiles(self) -> None:
        registry = script.FixedProfileRegistry.load(ROOT / "configs/fixed_profiles/profile_registry.json")
        thresholds = {
            entry.profile_id: entry.metadata["digit_template_min_confidence"]
            for entry in registry.profiles
        }
        self.assertEqual(
            thresholds["fc_online_1920x1080_physical_external_scale150"]["sell.min_price"],
            0.65,
        )
        self.assertEqual(
            thresholds["fc_online_1600x900_physical_laptop_scale125"]["sell.min_price"],
            0.5,
        )

    def test_internal_dispatcher_exposes_sell_without_running_live(self) -> None:
        from scripts import fc_auto_cli

        self.assertIn("run-live-sell-workflow", fc_auto_cli._COMMAND_MODULES)


if __name__ == "__main__":
    unittest.main()
