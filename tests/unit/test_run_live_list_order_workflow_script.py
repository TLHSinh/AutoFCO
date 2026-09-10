from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.workflow.live_buy_models import LiveBuyWorkflowError
from fc_auto.workflow.live_list_order_models import ListOrderSide

from scripts.run_live_list_order_workflow import (
    _validate_cli,
    _workflow_capability_status,
    build_parser,
    main,
)


ROOT = Path(__file__).resolve().parents[2]


class RunLiveListOrderWorkflowScriptTests(unittest.TestCase):
    def test_reorder_hover_delay_defaults_to_twenty_ms(self) -> None:
        args = build_parser().parse_args([])

        self.assertEqual(20, args.list_order_hover_delay_ms)
        self.assertFalse(args.skip_list_order_reorder_readiness)

    def test_reorder_readiness_skip_requires_explicit_flag(self) -> None:
        args = build_parser().parse_args(["--skip-list-order-reorder-readiness"])

        self.assertTrue(args.skip_list_order_reorder_readiness)

    def test_negative_reorder_hover_delay_is_rejected(self) -> None:
        args = build_parser().parse_args([
            "--mode", "monitor-test",
            "--workflow", "list-order-buy",
            "--verify-window",
            "--enable-real-actions",
            "--list-order-hover-delay-ms", "-1",
        ])

        with self.assertRaisesRegex(LiveBuyWorkflowError, "must be >= 0"):
            _validate_cli(args, ListOrderSide.BUY)

    def test_dry_run_info_does_not_inspect_or_click(self) -> None:
        output: list[str] = []
        self.assertEqual(0, main(["--dry-run-info"], output=output.append))
        self.assertIn("unvalidated", " ".join(output))

    def test_monitor_rejects_submit_flags(self) -> None:
        args = build_parser().parse_args([
            "--mode", "monitor-test",
            "--workflow", "list-order-buy",
            "--verify-window",
            "--enable-real-actions",
            "--allow-submit-buy",
        ])
        with self.assertRaisesRegex(LiveBuyWorkflowError, "non-submit"):
            _validate_cli(args, ListOrderSide.BUY)

    def test_sell_execute_requires_separate_static_tokens(self) -> None:
        args = build_parser().parse_args([
            "--mode", "execute",
            "--workflow", "list-order-sell",
            "--verify-window",
            "--enable-real-actions",
            "--allow-submit-sell",
            "--reset-ratio-min", "0.7",
            "--reset-ratio-max", "1.5",
            "--confirm-submit-token", "CONFIRM_SINGLE_SELL",
            "--trusted-min-price-click-token", "TRUST_SELL_MIN_PRICE_CLICK",
        ])
        _validate_cli(args, ListOrderSide.SELL)

    def test_buy_tokens_cannot_authorize_sell(self) -> None:
        args = build_parser().parse_args([
            "--mode", "execute",
            "--workflow", "list-order-sell",
            "--verify-window",
            "--enable-real-actions",
            "--allow-submit-sell",
            "--reset-ratio-min", "0.7",
            "--reset-ratio-max", "1.5",
            "--confirm-submit-token", "CONFIRM_SINGLE_BUY",
            "--trusted-max-price-click-token", "TRUST_BUY_MAX_PRICE_CLICK",
        ])
        with self.assertRaisesRegex(LiveBuyWorkflowError, "CONFIRM_SINGLE_SELL"):
            _validate_cli(args, ListOrderSide.SELL)

    def test_registry_keeps_both_new_execute_capabilities_unvalidated(self) -> None:
        registry = ROOT / "configs/fixed_profiles/profile_registry.json"
        profile_id = "fc_online_1600x900_physical_laptop_scale125"
        self.assertEqual("unvalidated", _workflow_capability_status(registry, profile_id, ListOrderSide.BUY))
        self.assertEqual("unvalidated", _workflow_capability_status(registry, profile_id, ListOrderSide.SELL))


if __name__ == "__main__":
    unittest.main()
