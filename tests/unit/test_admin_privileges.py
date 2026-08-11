from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import unittest

from fc_auto.ui import admin_privileges


class AdminPrivilegesTests(unittest.TestCase):
    def test_is_running_as_admin_can_be_mocked_true_and_false(self) -> None:
        with patch.object(admin_privileges.os, "name", "nt"), patch.object(
            admin_privileges.ctypes.windll.shell32, "IsUserAnAdmin", return_value=1
        ):
            self.assertTrue(admin_privileges.is_running_as_admin())
        with patch.object(admin_privileges.os, "name", "nt"), patch.object(
            admin_privileges.ctypes.windll.shell32, "IsUserAnAdmin", return_value=0
        ):
            self.assertFalse(admin_privileges.is_running_as_admin())

    def test_safe_relaunch_args_keep_language_and_drop_secrets(self) -> None:
        args = admin_privileges.build_safe_relaunch_args(
            [
                "--language",
                "en",
                "--confirm-submit-token",
                "CONFIRM_SINGLE_BUY",
                "--trusted-max-price-click-token",
                "TRUST_BUY_MAX_PRICE_CLICK",
                "ARM SINGLE BUY",
            ]
        )
        self.assertEqual(args, ["--language", "en"])
        joined = " ".join(args)
        self.assertNotIn("CONFIRM_SINGLE_BUY", joined)
        self.assertNotIn("ARM SINGLE BUY", joined)

    def test_source_does_not_use_shell_true(self) -> None:
        source = Path("src/fc_auto/ui/admin_privileges.py").read_text(encoding="utf-8")
        self.assertNotIn("shell=True", source)


if __name__ == "__main__":
    unittest.main()
