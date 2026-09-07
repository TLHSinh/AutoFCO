from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

from fc_auto import runtime_paths


class RuntimePathsTests(unittest.TestCase):
    def tearDown(self) -> None:
        if hasattr(sys, "frozen"):
            delattr(sys, "frozen")
        if hasattr(sys, "_MEIPASS"):
            delattr(sys, "_MEIPASS")

    def test_source_mode_resolves_project_root(self) -> None:
        self.assertFalse(runtime_paths.is_frozen_app())
        self.assertEqual(runtime_paths.app_root(), runtime_paths.source_project_root())

    def test_frozen_mode_resolves_app_root_from_executable(self) -> None:
        original_executable = sys.executable
        with tempfile.TemporaryDirectory() as tmp:
            try:
                sys.frozen = True  # type: ignore[attr-defined]
                sys.executable = str(Path(tmp) / "FC Auto Live BUY.exe")
                self.assertEqual(runtime_paths.app_root(), Path(tmp))
            finally:
                sys.executable = original_executable

    def test_frozen_resource_prefers_external_portable_file(self) -> None:
        original_executable = sys.executable
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "configs" / "ui" / "live_buy_ui_settings.json"
            target.parent.mkdir(parents=True)
            target.write_text("{}", encoding="utf-8")
            try:
                sys.frozen = True  # type: ignore[attr-defined]
                sys.executable = str(root / "FC Auto Live BUY.exe")
                self.assertEqual(
                    runtime_paths.resolve_resource_path("configs/ui/live_buy_ui_settings.json"),
                    target,
                )
            finally:
                sys.executable = original_executable

    def test_ensure_portable_runtime_dirs_creates_writable_exports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            runtime_paths.ensure_portable_runtime_dirs(tmp)
            for relative in ("exports/logs", "exports/diagnostics", "exports/captures", "configs/ui"):
                self.assertTrue((Path(tmp) / relative).is_dir())


if __name__ == "__main__":
    unittest.main()
