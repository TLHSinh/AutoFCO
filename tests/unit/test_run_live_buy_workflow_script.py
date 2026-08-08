from __future__ import annotations

from dataclasses import dataclass
import importlib.util
from pathlib import Path
import unittest

from fc_auto.workflow.live_buy_models import (
    LiveBuyConfig,
    LiveBuySchedule,
    LiveBuyState,
)


ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = ROOT / "scripts/run_live_buy_workflow.py"


def load_script():
    spec = importlib.util.spec_from_file_location("run_live_buy_workflow", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@dataclass
class StubGuard:
    confirmation_click_count: int = 0


class StubResult:
    final_state = LiveBuyState.STOPPED
    success = True
    submission_guard = StubGuard()
    message = "stub complete"

    def to_dict(self):
        return {"status": "stub"}


class StubWorkflow:
    def __init__(self, config: LiveBuyConfig) -> None:
        self.config = config
        self.run_calls = 0

    def run(self):
        self.run_calls += 1
        return StubResult()


def stub_config(*, mode: str, real: bool) -> LiveBuyConfig:
    return LiveBuyConfig(
        mode=mode,
        favorite_row_index=3,
        schedule=LiveBuySchedule(start_now=True),
        enable_real_actions=real,
        allow_submit_buy=real and mode == "execute",
        confirm_submit_token="CONFIRM_SINGLE_BUY" if real and mode == "execute" else None,
        trusted_max_price_click_token=(
            "TRUST_BUY_MAX_PRICE_CLICK" if real and mode == "execute" else None
        ),
        reset_ratio_min=0.5 if mode == "execute" else None,
        reset_ratio_max=1.5 if mode == "execute" else None,
        interactive_arm_confirmed=real,
    )


class LiveBuyScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.script = load_script()

    def test_default_mode_is_guidance_only(self) -> None:
        output: list[str] = []
        calls: list[object] = []

        def builder(*args):
            calls.append(args)
            raise AssertionError("builder must not run")

        code = self.script.main([], output=output.append, workflow_builder=builder)
        self.assertEqual(code, 0)
        self.assertFalse(calls)
        self.assertIn("no window enumeration, capture, OCR, click, or typing", " ".join(output))

    def test_dry_run_info_is_non_action_guidance(self) -> None:
        output: list[str] = []
        code = self.script.main(["--dry-run-info"], output=output.append)
        self.assertEqual(code, 0)
        self.assertIn("never submit", " ".join(output))

    def test_live_mode_requires_verify_window(self) -> None:
        output: list[str] = []
        code = self.script.main(
            ["--mode", "execute", "--start-now"],
            output=output.append,
        )
        self.assertEqual(code, 2)
        self.assertIn("--verify-window", " ".join(output))

    def test_click_smoke_dry_run_without_enable_real_actions_does_not_prompt(self) -> None:
        output: list[str] = []
        prompts: list[str] = []
        workflow = StubWorkflow(stub_config(mode="click-smoke-test", real=False))

        def builder(args, armed, run_id):
            self.assertFalse(armed)
            return (workflow, None)

        code = self.script.main(
            ["--mode", "click-smoke-test", "--start-now", "--verify-window"],
            input_func=lambda prompt: prompts.append(prompt) or "",
            output=output.append,
            workflow_builder=builder,
        )
        self.assertEqual(code, 0)
        self.assertFalse(prompts)
        self.assertIn("DRY-RUN WOULD_CLICK", "\n".join(output))

    def test_click_smoke_real_mode_requires_exact_arm_text(self) -> None:
        calls: list[object] = []
        code = self.script.main(
            [
                "--mode",
                "click-smoke-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
            ],
            input_func=lambda prompt: "wrong",
            output=lambda value: None,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(calls)

    def test_execute_real_mode_requires_arm_single_buy_text(self) -> None:
        prompts: list[str] = []
        workflow = StubWorkflow(stub_config(mode="execute", real=True))

        def builder(args, armed, run_id):
            self.assertTrue(armed)
            return (workflow, None)

        code = self.script.main(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-buy",
                "--confirm-submit-token",
                "CONFIRM_SINGLE_BUY",
                "--trusted-max-price-click-token",
                "TRUST_BUY_MAX_PRICE_CLICK",
                "--reset-ratio-min",
                "0.5",
                "--reset-ratio-max",
                "1.5",
            ],
            input_func=lambda prompt: prompts.append(prompt) or "ARM SINGLE BUY",
            output=lambda value: None,
            workflow_builder=builder,
        )
        self.assertEqual(code, 0)
        self.assertIn("ARM SINGLE BUY", prompts[0])

    def test_monitor_test_requires_real_actions(self) -> None:
        calls: list[object] = []
        output: list[str] = []
        code = self.script.main(
            ["--mode", "monitor-test", "--start-now", "--verify-window"],
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(calls)
        self.assertIn("--enable-real-actions", " ".join(output))

    def test_monitor_test_requires_exact_arm_phrase(self) -> None:
        prompts: list[str] = []
        workflow = StubWorkflow(stub_config(mode="monitor-test", real=True))

        def builder(args, armed, run_id):
            self.assertTrue(armed)
            return (workflow, None)

        code = self.script.main(
            [
                "--mode",
                "monitor-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
            ],
            input_func=lambda prompt: prompts.append(prompt) or "ARM BUY MONITOR TEST",
            output=lambda value: None,
            workflow_builder=builder,
        )
        self.assertEqual(code, 0)
        self.assertIn("ARM BUY MONITOR TEST", prompts[0])

    def test_monitor_test_rejects_submit_flags_fail_closed(self) -> None:
        calls: list[object] = []
        output: list[str] = []
        code = self.script.main(
            [
                "--mode",
                "monitor-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-buy",
            ],
            input_func=lambda prompt: "ARM BUY MONITOR TEST",
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(calls)
        self.assertIn("non-submit", " ".join(output))

    def test_reset_price_test_requires_real_actions(self) -> None:
        calls: list[object] = []
        output: list[str] = []
        code = self.script.main(
            ["--mode", "reset-price-test", "--start-now", "--verify-window"],
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(calls)
        self.assertIn("--enable-real-actions", " ".join(output))

    def test_reset_price_test_requires_exact_arm_phrase(self) -> None:
        prompts: list[str] = []
        workflow = StubWorkflow(stub_config(mode="reset-price-test", real=True))

        def builder(args, armed, run_id):
            self.assertTrue(armed)
            return (workflow, None)

        code = self.script.main(
            [
                "--mode",
                "reset-price-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
            ],
            input_func=lambda prompt: prompts.append(prompt) or "ARM BUY RESET PRICE TEST",
            output=lambda value: None,
            workflow_builder=builder,
        )
        self.assertEqual(code, 0)
        self.assertIn("ARM BUY RESET PRICE TEST", prompts[0])

    def test_reset_price_test_rejects_submit_flags_fail_closed(self) -> None:
        calls: list[object] = []
        output: list[str] = []
        code = self.script.main(
            [
                "--mode",
                "reset-price-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-buy",
            ],
            input_func=lambda prompt: "ARM BUY RESET PRICE TEST",
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(calls)
        self.assertIn("non-submit", " ".join(output))

    def test_submit_permission_requires_all_gates(self) -> None:
        args = self.script.build_parser().parse_args(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-buy",
                "--confirm-submit-token",
                "CONFIRM_SINGLE_BUY",
                "--trusted-max-price-click-token",
                "TRUST_BUY_MAX_PRICE_CLICK",
                "--reset-ratio-min",
                "0.5",
                "--reset-ratio-max",
                "1.5",
            ]
        )
        config = LiveBuyConfig(
            mode=args.mode,
            favorite_row_index=args.favorite_row_index,
            schedule=LiveBuySchedule(start_now=True),
            enable_real_actions=True,
            allow_submit_buy=args.allow_submit_buy,
            confirm_submit_token=args.confirm_submit_token,
            trusted_max_price_click_token=args.trusted_max_price_click_token,
            reset_ratio_min=args.reset_ratio_min,
            reset_ratio_max=args.reset_ratio_max,
            interactive_arm_confirmed=True,
        )
        self.assertTrue(config.submit_permission)
        self.assertTrue(config.trusted_max_price_click_token_valid)

    def test_parser_exposes_deterministic_timing_options(self) -> None:
        args = self.script.build_parser().parse_args(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--loop-delay-ms",
                "30",
                "--max-iterations",
                "12",
                "--foreground-acquire-timeout-ms",
                "9000",
                "--foreground-poll-ms",
                "50",
                "--foreground-stable-ms",
                "150",
                "--post-submit-reopen-delay-ms",
                "800",
                "--post-submit-verify-timeout-ms",
                "4500",
                "--post-submit-verify-poll-ms",
                "175",
                "--order-row-ocr-retry-limit",
                "6",
                "--order-row-ocr-retry-delay-ms",
                "160",
                "--trusted-max-price-click-token",
                "TRUST_BUY_MAX_PRICE_CLICK",
                "--reset-ratio-min",
                "0.9",
                "--reset-ratio-max",
                "1.1",
            ]
        )
        self.assertEqual(args.loop_delay_ms, 30)
        self.assertEqual(args.max_iterations, 12)
        self.assertEqual(args.foreground_acquire_timeout_ms, 9000)
        self.assertEqual(args.foreground_poll_ms, 50)
        self.assertEqual(args.foreground_stable_ms, 150)
        self.assertEqual(args.post_submit_reopen_delay_ms, 800)
        self.assertEqual(args.post_submit_verify_timeout_ms, 4500)
        self.assertEqual(args.post_submit_verify_poll_ms, 175)
        self.assertEqual(args.order_row_ocr_retry_limit, 6)
        self.assertEqual(args.order_row_ocr_retry_delay_ms, 160)
        self.assertEqual(args.trusted_max_price_click_token, "TRUST_BUY_MAX_PRICE_CLICK")
        self.assertEqual(args.reset_ratio_min, 0.9)
        self.assertEqual(args.reset_ratio_max, 1.1)

    def test_parser_accepts_timeout_recovery_options(self) -> None:
        args = self.script.build_parser().parse_args(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--timeout-recovery-policy",
                "favorite-row-reload",
                "--timeout-recovery-anchor-row-index",
                "1",
                "--timeout-recovery-anchor-row-delay-ms",
                "300",
                "--timeout-recovery-target-row-delay-ms",
                "1000",
                "--timeout-recovery-max-attempts",
                "20",
                "--timeout-recovery-slow-iterations-after",
                "2",
                "--row-reload-on-reset-candidate-rejected",
            ]
        )
        self.assertEqual(args.timeout_recovery_policy, "favorite-row-reload")
        self.assertEqual(args.timeout_recovery_anchor_row_index, 1)
        self.assertEqual(args.timeout_recovery_anchor_row_delay_ms, 300)
        self.assertEqual(args.timeout_recovery_target_row_delay_ms, 1000)
        self.assertEqual(args.timeout_recovery_max_attempts, 20)
        self.assertEqual(args.timeout_recovery_slow_iterations_after, 2)
        self.assertTrue(args.row_reload_on_reset_candidate_rejected)

    def test_parser_accepts_adaptive_pacing_options(self) -> None:
        args = self.script.build_parser().parse_args(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--adaptive-pacing-enabled",
                "--adaptive-pacing-fast-iterations",
                "50",
                "--adaptive-pacing-slow-iterations",
                "10",
                "--adaptive-pacing-slowdown-percent",
                "300",
                "--adaptive-pacing-include-row-select",
            ]
        )
        self.assertTrue(args.adaptive_pacing_enabled)
        self.assertEqual(args.adaptive_pacing_fast_iterations, 50)
        self.assertEqual(args.adaptive_pacing_slow_iterations, 10)
        self.assertEqual(args.adaptive_pacing_slowdown_percent, 300)
        self.assertTrue(args.adaptive_pacing_include_row_select)

    def test_parser_uses_conservative_buy_readiness_defaults(self) -> None:
        args = self.script.build_parser().parse_args(
            ["--mode", "monitor-test", "--start-now", "--verify-window", "--enable-real-actions"]
        )
        self.assertEqual(args.after_row_select_ms, 1000)
        self.assertEqual(args.after_open_click_ms, 700)
        self.assertEqual(args.buy_window_open_timeout_ms, 4000)
        self.assertEqual(args.ocr_retry_delay_ms, 150)
        self.assertTrue(args.stop_on_reset)

    def test_parser_accepts_reset_price_test_and_price_input_options(self) -> None:
        args = self.script.build_parser().parse_args(
            [
                "--mode",
                "reset-price-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--price-input-verify-timeout-ms",
                "2500",
                "--price-input-poll-ms",
                "100",
                "--price-input-stable-reads",
                "1",
            ]
        )
        self.assertEqual(args.mode, "reset-price-test")
        self.assertEqual(args.price_input_verify_timeout_ms, 2500)
        self.assertEqual(args.price_input_poll_ms, 100)
        self.assertEqual(args.price_input_stable_reads, 1)
        self.assertEqual(args.after_max_price_click_ms, 150)

    def test_parser_accepts_stop_on_reset_flag_and_zero_loop_delay(self) -> None:
        args = self.script.build_parser().parse_args(
            [
                "--mode",
                "monitor-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--stop-on-reset",
                "--loop-delay-ms",
                "0",
            ]
        )
        self.assertTrue(args.stop_on_reset)
        self.assertEqual(args.loop_delay_ms, 0)

    def test_parser_accepts_submit_fast_path_options(self) -> None:
        args = self.script.build_parser().parse_args(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--submit-fast-path",
                "--submit-fast-after-max-price-click-ms",
                "75",
                "--submit-fast-force-fast-timing",
                "--submit-fast-defer-noncritical-flush",
                "--submit-fast-precompute-static-prechecks",
                "--submit-fast-keep-confirm-button-ready",
                "--submit-fast-skip-confirm-button-ready",
                "--allow-submit-fast-readiness-skip-under-50ms",
            ]
        )
        self.assertTrue(args.submit_fast_path)
        self.assertEqual(args.submit_fast_after_max_price_click_ms, 75)
        self.assertTrue(args.submit_fast_force_fast_timing)
        self.assertTrue(args.submit_fast_defer_noncritical_flush)
        self.assertTrue(args.submit_fast_precompute_static_prechecks)
        self.assertTrue(args.submit_fast_keep_confirm_button_ready)
        self.assertTrue(args.submit_fast_skip_confirm_button_ready)
        self.assertTrue(args.allow_submit_fast_readiness_skip_under_50ms)

    def test_submit_fast_path_rejects_non_execute_before_arming(self) -> None:
        calls: list[object] = []
        prompts: list[str] = []
        output: list[str] = []
        code = self.script.main(
            [
                "--mode",
                "monitor-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--submit-fast-path",
            ],
            input_func=lambda prompt: prompts.append(prompt) or "ARM BUY MONITOR TEST",
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(prompts)
        self.assertFalse(calls)
        self.assertIn("execute mode", " ".join(output))

    def test_submit_fast_path_rejects_disabled_confirm_button_ready(self) -> None:
        calls: list[object] = []
        prompts: list[str] = []
        output: list[str] = []
        code = self.script.main(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-buy",
                "--confirm-submit-token",
                "CONFIRM_SINGLE_BUY",
                "--trusted-max-price-click-token",
                "TRUST_BUY_MAX_PRICE_CLICK",
                "--reset-ratio-min",
                "0.5",
                "--reset-ratio-max",
                "1.5",
                "--submit-fast-path",
                "--no-submit-fast-keep-confirm-button-ready",
            ],
            input_func=lambda prompt: prompts.append(prompt) or "ARM SINGLE BUY",
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(prompts)
        self.assertFalse(calls)
        self.assertIn("must remain enabled", " ".join(output))

    def test_submit_fast_skip_confirm_ready_requires_submit_fast_path(self) -> None:
        calls: list[object] = []
        prompts: list[str] = []
        output: list[str] = []
        code = self.script.main(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-buy",
                "--confirm-submit-token",
                "CONFIRM_SINGLE_BUY",
                "--trusted-max-price-click-token",
                "TRUST_BUY_MAX_PRICE_CLICK",
                "--reset-ratio-min",
                "0.5",
                "--reset-ratio-max",
                "1.5",
                "--submit-fast-skip-confirm-button-ready",
            ],
            input_func=lambda prompt: prompts.append(prompt) or "ARM SINGLE BUY",
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(prompts)
        self.assertFalse(calls)
        self.assertIn("requires --submit-fast-path", " ".join(output))

    def test_submit_fast_skip_confirm_ready_rejects_monitor_test(self) -> None:
        calls: list[object] = []
        prompts: list[str] = []
        output: list[str] = []
        code = self.script.main(
            [
                "--mode",
                "monitor-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--submit-fast-path",
                "--submit-fast-skip-confirm-button-ready",
            ],
            input_func=lambda prompt: prompts.append(prompt) or "ARM BUY MONITOR TEST",
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(prompts)
        self.assertFalse(calls)
        self.assertIn("execute mode", " ".join(output))

    def test_submit_fast_skip_confirm_ready_under_50_requires_ack(self) -> None:
        calls: list[object] = []
        prompts: list[str] = []
        output: list[str] = []
        code = self.script.main(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-buy",
                "--confirm-submit-token",
                "CONFIRM_SINGLE_BUY",
                "--trusted-max-price-click-token",
                "TRUST_BUY_MAX_PRICE_CLICK",
                "--reset-ratio-min",
                "0.5",
                "--reset-ratio-max",
                "1.5",
                "--submit-fast-path",
                "--submit-fast-after-max-price-click-ms",
                "20",
                "--submit-fast-skip-confirm-button-ready",
            ],
            input_func=lambda prompt: prompts.append(prompt) or "ARM SINGLE BUY",
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(prompts)
        self.assertFalse(calls)
        self.assertIn("--allow-submit-fast-readiness-skip-under-50ms", " ".join(output))

    def test_submit_fast_skip_confirm_ready_under_50_with_ack_passes_validation(self) -> None:
        workflow = StubWorkflow(stub_config(mode="execute", real=True))

        def builder(args, armed, run_id):
            self.assertTrue(armed)
            self.assertTrue(args.submit_fast_skip_confirm_button_ready)
            self.assertTrue(args.allow_submit_fast_readiness_skip_under_50ms)
            return (workflow, None)

        code = self.script.main(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-buy",
                "--confirm-submit-token",
                "CONFIRM_SINGLE_BUY",
                "--trusted-max-price-click-token",
                "TRUST_BUY_MAX_PRICE_CLICK",
                "--reset-ratio-min",
                "0.5",
                "--reset-ratio-max",
                "1.5",
                "--submit-fast-path",
                "--submit-fast-after-max-price-click-ms",
                "20",
                "--submit-fast-skip-confirm-button-ready",
                "--allow-submit-fast-readiness-skip-under-50ms",
            ],
            input_func=lambda prompt: "ARM SINGLE BUY",
            output=lambda value: None,
            workflow_builder=builder,
        )
        self.assertEqual(code, 0)

    def test_submit_fast_keep_and_skip_confirm_ready_conflict(self) -> None:
        calls: list[object] = []
        prompts: list[str] = []
        output: list[str] = []
        code = self.script.main(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-buy",
                "--confirm-submit-token",
                "CONFIRM_SINGLE_BUY",
                "--trusted-max-price-click-token",
                "TRUST_BUY_MAX_PRICE_CLICK",
                "--reset-ratio-min",
                "0.5",
                "--reset-ratio-max",
                "1.5",
                "--submit-fast-path",
                "--submit-fast-keep-confirm-button-ready",
                "--submit-fast-skip-confirm-button-ready",
            ],
            input_func=lambda prompt: prompts.append(prompt) or "ARM SINGLE BUY",
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(prompts)
        self.assertFalse(calls)
        self.assertIn("conflicts", " ".join(output))

    def test_parser_accepts_digit_template_shadow_options(self) -> None:
        args = self.script.build_parser().parse_args(
            [
                "--mode",
                "monitor-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--digit-template-shadow",
                "--digit-template-template-dir",
                "configs/ocr_digit_templates/fc_online_1920x1080_physical/v1",
                "--digit-template-min-score",
                "0.89",
                "--digit-template-min-margin",
                "0.07",
                "--digit-template-strict-min-score",
                "0.93",
                "--digit-template-strict-min-margin",
                "0.09",
                "--digit-template-log-file",
                "exports/logs/shadow.jsonl",
                "--digit-template-save-debug-failures",
            ]
        )
        self.assertTrue(args.digit_template_shadow)
        self.assertEqual(args.digit_template_min_score, 0.89)
        self.assertEqual(args.digit_template_min_margin, 0.07)
        self.assertEqual(args.digit_template_strict_min_score, 0.93)
        self.assertEqual(args.digit_template_strict_min_margin, 0.09)
        self.assertEqual(args.digit_template_log_file, Path("exports/logs/shadow.jsonl"))
        self.assertTrue(args.digit_template_save_debug_failures)

    def test_parser_exposes_max_price_ocr_source_with_engine_default(self) -> None:
        args = self.script.build_parser().parse_args(
            ["--mode", "monitor-test", "--start-now", "--verify-window", "--enable-real-actions"]
        )
        self.assertEqual(args.max_price_ocr_source, "engine")
        args = self.script.build_parser().parse_args(
            [
                "--mode",
                "monitor-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--max-price-ocr-source",
                "digit-template",
            ]
        )
        self.assertEqual(args.max_price_ocr_source, "digit-template")

    def test_parser_accepts_reset_window_and_fast_reopen_policy_options(self) -> None:
        args = self.script.build_parser().parse_args(
            [
                "--mode",
                "monitor-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--reset-window-start",
                "03:55",
                "--reset-window-end",
                "04:15",
                "--favorite-page-ready-policy",
                "delay-only",
                "--max-iterations",
                "0",
                "--max-monitor-seconds",
                "0",
            ]
        )
        self.assertEqual(args.reset_window_start, "03:55")
        self.assertEqual(args.reset_window_end, "04:15")
        self.assertEqual(args.favorite_page_ready_policy, "delay-only")
        self.assertEqual(args.max_iterations, 0)
        self.assertEqual(args.max_monitor_seconds, 0)

    def test_reset_window_config_normalizes_hhmm_and_hhmmss_for_summary(self) -> None:
        config = LiveBuyConfig(
            mode="monitor-test",
            favorite_row_index=3,
            schedule=LiveBuySchedule(start_now=True),
            enable_real_actions=True,
            interactive_arm_confirmed=True,
            reset_window_start="03:55",
            reset_window_end="04:15:30",
        )
        summary = self.script._arming_summary(config)
        self.assertIn("reset_window: 03:55:00-04:15:30", summary)
        self.assertIn("reset_window_active: true", summary)
        self.assertIn("reset_window_start_seconds: 14100", summary)
        self.assertIn("reset_window_end_seconds: 15330", summary)
        self.assertIn("max_iterations_user_value: 1000", summary)
        self.assertIn("iteration_cap_enabled: true", summary)
        self.assertIn("max_monitor_seconds_user_value: 240", summary)
        self.assertIn("monitor_seconds_cap_enabled: true", summary)

    def test_safety_max_retry_never_uses_zero_for_unlimited_reset_window_caps(self) -> None:
        self.assertEqual(self.script._safety_max_retry_for_workflow(0), 1_000_000)
        self.assertEqual(self.script._safety_max_retry_for_workflow(5), 5)

    def test_reset_window_options_allow_guarded_execute_mode(self) -> None:
        prompts: list[str] = []
        workflow = StubWorkflow(stub_config(mode="execute", real=True))

        def builder(args, armed, run_id):
            self.assertTrue(armed)
            self.assertEqual(args.reset_window_start, "03:55:00")
            self.assertEqual(args.reset_window_end, "04:15:00")
            return (workflow, None)

        code = self.script.main(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-buy",
                "--confirm-submit-token",
                "CONFIRM_SINGLE_BUY",
                "--trusted-max-price-click-token",
                "TRUST_BUY_MAX_PRICE_CLICK",
                "--reset-ratio-min",
                "0.5",
                "--reset-ratio-max",
                "1.5",
                "--reset-window-start",
                "03:55",
                "--reset-window-end",
                "04:15",
            ],
            input_func=lambda prompt: prompts.append(prompt) or "ARM SINGLE BUY",
            output=lambda value: None,
            workflow_builder=builder,
        )
        self.assertEqual(code, 0)
        self.assertIn("ARM SINGLE BUY", prompts[0])

    def test_reset_window_requires_start_and_end_together(self) -> None:
        calls: list[object] = []
        output: list[str] = []
        code = self.script.main(
            [
                "--mode",
                "monitor-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--reset-window-start",
                "03:55",
            ],
            input_func=lambda prompt: "ARM BUY MONITOR TEST",
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(calls)
        self.assertIn("supplied together", " ".join(output))

    def test_invalid_reset_window_time_rejects_before_arming_prompt(self) -> None:
        calls: list[object] = []
        prompts: list[str] = []
        output: list[str] = []
        code = self.script.main(
            [
                "--mode",
                "monitor-test",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--reset-window-start",
                "24:00:00",
                "--reset-window-end",
                "04:15:00",
            ],
            input_func=lambda prompt: prompts.append(prompt) or "ARM BUY MONITOR TEST",
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(prompts)
        self.assertFalse(calls)
        self.assertIn("hour", " ".join(output))

    def test_execute_accepts_digit_template_max_price_source_with_all_gates(self) -> None:
        prompts: list[str] = []
        workflow = StubWorkflow(stub_config(mode="execute", real=True))

        def builder(args, armed, run_id):
            self.assertTrue(armed)
            self.assertEqual(args.max_price_ocr_source, "digit-template")
            return (workflow, None)

        code = self.script.main(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--allow-submit-buy",
                "--confirm-submit-token",
                "CONFIRM_SINGLE_BUY",
                "--trusted-max-price-click-token",
                "TRUST_BUY_MAX_PRICE_CLICK",
                "--reset-ratio-min",
                "0.5",
                "--reset-ratio-max",
                "1.5",
                "--max-price-ocr-source",
                "digit-template",
            ],
            input_func=lambda prompt: prompts.append(prompt) or "ARM SINGLE BUY",
            output=lambda value: None,
            workflow_builder=builder,
        )
        self.assertEqual(code, 0)
        self.assertIn("ARM SINGLE BUY", prompts[0])

    def test_execute_rejects_digit_template_source_when_submit_gate_missing(self) -> None:
        calls: list[object] = []
        output: list[str] = []
        code = self.script.main(
            [
                "--mode",
                "execute",
                "--start-now",
                "--verify-window",
                "--enable-real-actions",
                "--max-price-ocr-source",
                "digit-template",
            ],
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(calls)
        self.assertIn("--allow-submit-buy", " ".join(output))

    def test_execute_rejects_missing_or_invalid_trusted_max_price_token(self) -> None:
        for token, expected in ((None, "requires --trusted-max-price-click-token"), ("BAD", "invalid")):
            with self.subTest(token=token):
                calls: list[object] = []
                output: list[str] = []
                args = [
                    "--mode",
                    "execute",
                    "--start-now",
                    "--verify-window",
                    "--enable-real-actions",
                    "--allow-submit-buy",
                    "--confirm-submit-token",
                    "CONFIRM_SINGLE_BUY",
                    "--reset-ratio-min",
                    "0.5",
                    "--reset-ratio-max",
                    "1.5",
                ]
                if token is not None:
                    args.extend(["--trusted-max-price-click-token", token])
                code = self.script.main(
                    args,
                    output=output.append,
                    workflow_builder=lambda *values: calls.append(values),
                )
                self.assertEqual(code, 2)
                self.assertFalse(calls)
                self.assertIn(expected, " ".join(output))

    def test_digit_template_shadow_rejects_click_smoke_mode(self) -> None:
        calls: list[object] = []
        output: list[str] = []
        code = self.script.main(
            [
                "--mode",
                "click-smoke-test",
                "--start-now",
                "--verify-window",
                "--digit-template-shadow",
            ],
            output=output.append,
            workflow_builder=lambda *args: calls.append(args),
        )
        self.assertEqual(code, 2)
        self.assertFalse(calls)
        self.assertIn("monitor-test, reset-price-test, and execute", " ".join(output))

    def test_dry_run_info_mentions_manual_foreground_handoff(self) -> None:
        output: list[str] = []
        code = self.script.main(["--dry-run-info"], output=output.append)
        self.assertEqual(code, 0)
        self.assertIn("manually switch to FC Online", " ".join(output))

    def test_console_formatter_is_concise(self) -> None:
        import logging

        formatter = self.script._LiveBuyConsoleFormatter()
        record = logging.LogRecord(
            "test",
            logging.INFO,
            "x",
            1,
            "Switch to FC Online now.",
            (),
            None,
        )
        record.event_type = "WAITING_FOR_GAME_FOREGROUND"
        record.metadata = {"target_id": None, "state": "WAITING_FOR_GAME_FOREGROUND"}
        line = formatter.format(record)
        self.assertIn("WAITING_FOR_GAME_FOREGROUND", line)
        self.assertIn("Switch to FC Online now.", line)
        self.assertNotIn('"metadata"', line)

    def test_script_contains_no_sell_or_keyboard_execution(self) -> None:
        source = SCRIPT_PATH.read_text(encoding="utf-8")
        self.assertNotIn("sell_workflow", source.lower())
        self.assertNotIn("KeyboardController(dry_run=False)", source)
        self.assertNotIn("type_text", source)
        for forbidden in (
            "OpenProcess",
            "WriteProcessMemory",
            "SetForegroundWindow",
            "packet",
            "hook",
            "anti-cheat",
        ):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
