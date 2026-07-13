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

    def test_dry_run_without_enable_real_actions_does_not_prompt(self) -> None:
        output: list[str] = []
        prompts: list[str] = []
        workflow = StubWorkflow(stub_config(mode="execute", real=False))

        def builder(args, armed, run_id):
            self.assertFalse(armed)
            return (workflow, None)

        code = self.script.main(
            ["--mode", "execute", "--start-now", "--verify-window"],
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
            ]
        )
        config = LiveBuyConfig(
            mode=args.mode,
            favorite_row_index=args.favorite_row_index,
            schedule=LiveBuySchedule(start_now=True),
            enable_real_actions=True,
            allow_submit_buy=args.allow_submit_buy,
            confirm_submit_token=args.confirm_submit_token,
            interactive_arm_confirmed=True,
        )
        self.assertTrue(config.submit_permission)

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
            ]
        )
        self.assertEqual(args.loop_delay_ms, 30)
        self.assertEqual(args.max_iterations, 12)
        self.assertEqual(args.foreground_acquire_timeout_ms, 9000)
        self.assertEqual(args.foreground_poll_ms, 50)
        self.assertEqual(args.foreground_stable_ms, 150)

    def test_parser_uses_conservative_buy_readiness_defaults(self) -> None:
        args = self.script.build_parser().parse_args(
            ["--mode", "monitor-test", "--start-now", "--verify-window", "--enable-real-actions"]
        )
        self.assertEqual(args.after_row_select_ms, 1000)
        self.assertEqual(args.after_open_click_ms, 700)
        self.assertEqual(args.buy_window_open_timeout_ms, 4000)
        self.assertEqual(args.ocr_retry_delay_ms, 150)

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
