from __future__ import annotations

import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.ui import live_buy_process_runner as runner_module


PYSIDE_AVAILABLE = runner_module.PYSIDE_AVAILABLE
if PYSIDE_AVAILABLE:
    from PySide6.QtCore import QCoreApplication


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class LiveBuyProcessRunnerTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QCoreApplication.instance() or QCoreApplication([])

    def make_runner(self) -> runner_module.LiveBuyProcessRunner:
        return runner_module.LiveBuyProcessRunner(project_root=Path.cwd())

    def wait(self, runner: runner_module.LiveBuyProcessRunner, timeout_ms: int = 5000) -> None:
        runner.process.waitForFinished(timeout_ms)
        self._app.processEvents()

    def test_streams_stdout_stderr_and_parsed_event(self) -> None:
        runner = self.make_runner()
        stdout: list[str] = []
        stderr: list[str] = []
        events: list[object] = []
        runner.stdout_received.connect(stdout.append)
        runner.stderr_received.connect(stderr.append)
        runner.event_received.connect(events.append)
        runner.start(
            [
                "-c",
                "import sys; print('[12:00:00.000] BUY_WINDOW_READY - target_id=buy.max_price'); "
                "print('warning', file=sys.stderr)",
            ]
        )
        self.wait(runner)
        self.assertIn("BUY_WINDOW_READY", "".join(stdout))
        self.assertIn("warning", "".join(stderr))
        self.assertEqual(events[0].event_name, "BUY_WINDOW_READY")

    def test_sends_arming_only_after_matching_prompt(self) -> None:
        runner = self.make_runner()
        output: list[str] = []
        prompts: list[str] = []
        runner.stdout_received.connect(output.append)
        runner.arming_prompt_detected.connect(prompts.append)
        runner.start(
            [
                "-c",
                "value=input(\"Type exactly 'ARM BUY MONITOR TEST' to arm real clicks: \" ); "
                "print('armed=' + value)",
            ],
            arming_phrase="ARM BUY MONITOR TEST",
        )
        self.wait(runner)
        self.assertIn("armed=ARM BUY MONITOR TEST", "".join(output))
        self.assertEqual(prompts, ["ARM BUY MONITOR TEST"])

    def test_prevents_second_process_and_emergency_stop_terminates(self) -> None:
        runner = self.make_runner()
        runner.start(["-c", "import time; time.sleep(5)"])
        self._app.processEvents()
        with self.assertRaisesRegex(RuntimeError, "already running"):
            runner.start(["-c", "print('second')"])
        runner.emergency_stop()
        self.wait(runner, 1000)
        self.assertFalse(runner.is_running)

    def test_stop_paths_do_not_block_on_wait_for_finished(self) -> None:
        source = Path("src/fc_auto/ui/live_buy_process_runner.py").read_text(encoding="utf-8")
        self.assertNotIn("waitForFinished(", source)

    def test_source_never_uses_shell_true(self) -> None:
        source = Path("src/fc_auto/ui/live_buy_process_runner.py").read_text(encoding="utf-8")
        self.assertNotIn("shell=True", source)

    def test_admin_required_process_is_blocked_before_start(self) -> None:
        runner = self.make_runner()
        with self.assertRaisesRegex(RuntimeError, "ADMIN_REQUIRED_NOT_ELEVATED"):
            runner.start(
                ["-c", "print('must not run')"],
                admin_required=True,
                admin_elevated=False,
            )
        self.assertFalse(runner.is_running)


if __name__ == "__main__":
    unittest.main()
