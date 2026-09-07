from __future__ import annotations

import types
import unittest
from unittest.mock import patch

from scripts import fc_auto_cli


class FcAutoCliDispatchTests(unittest.TestCase):
    def test_help_returns_zero(self) -> None:
        self.assertEqual(fc_auto_cli.dispatch(["--help"]), 0)

    def test_invalid_command_returns_nonzero(self) -> None:
        self.assertEqual(fc_auto_cli.dispatch(["missing-command"]), 2)

    def test_run_live_buy_workflow_dry_run_routes_to_existing_main(self) -> None:
        called: list[list[str]] = []

        def fake_main(argv: list[str]) -> int:
            called.append(argv)
            return 0

        fake_module = types.SimpleNamespace(main=fake_main)
        with patch("importlib.import_module", return_value=fake_module) as import_module:
            code = fc_auto_cli.dispatch(
                ["--fc-auto-cli", "run-live-buy-workflow", "--dry-run-info"]
            )
        self.assertEqual(code, 0)
        import_module.assert_called_once_with("scripts.run_live_buy_workflow")
        self.assertEqual(called, [["--dry-run-info"]])


if __name__ == "__main__":
    unittest.main()
