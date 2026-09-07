from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from fc_auto.ui.command_launch import build_process_invocation


class PackagedCommandLaunchTests(unittest.TestCase):
    def test_source_mode_uses_python_and_source_script_arguments(self) -> None:
        invocation = build_process_invocation(
            ["scripts/run_live_buy_workflow.py", "--dry-run-info"],
            project_root=Path.cwd(),
        )
        self.assertEqual(invocation.program, sys.executable)
        self.assertEqual(invocation.arguments[0], "scripts/run_live_buy_workflow.py")
        self.assertTrue(invocation.add_source_pythonpath)

    def test_frozen_known_script_uses_cli_helper_and_internal_dispatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            helper = Path(tmp) / "FC Auto Live BUY CLI.exe"
            helper.write_text("", encoding="utf-8")
            with (
                patch("fc_auto.ui.command_launch.is_frozen_app", return_value=True),
                patch("fc_auto.ui.command_launch.app_root", return_value=Path(tmp)),
                patch("fc_auto.ui.command_launch.bundled_cli_executable", return_value=helper),
            ):
                invocation = build_process_invocation(
                    ["scripts/run_live_buy_workflow.py", "--dry-run-info"],
                    project_root=Path.cwd(),
                )
        self.assertEqual(invocation.program, str(helper))
        self.assertEqual(
            invocation.arguments,
            ("--fc-auto-cli", "run-live-buy-workflow", "--dry-run-info"),
        )
        self.assertFalse(invocation.add_source_pythonpath)

    def test_frozen_unknown_arguments_do_not_get_script_scaled_or_chained(self) -> None:
        with (
            patch("fc_auto.ui.command_launch.is_frozen_app", return_value=True),
            patch("fc_auto.ui.command_launch.app_root", return_value=Path("C:/portable")),
        ):
            invocation = build_process_invocation(["-c", "print('ok')"], project_root=Path.cwd())
        self.assertEqual(invocation.program, sys.executable)
        self.assertEqual(invocation.arguments, ("-c", "print('ok')"))
        self.assertFalse(invocation.add_source_pythonpath)


if __name__ == "__main__":
    unittest.main()
