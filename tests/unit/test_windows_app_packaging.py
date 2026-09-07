from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from scripts import build_windows_app


class WindowsAppPackagingTests(unittest.TestCase):
    def test_locates_project_icon(self) -> None:
        icon = build_windows_app.locate_icon()
        self.assertEqual(icon.name, "icon_auto_full.ico")
        self.assertTrue(icon.exists())

    def test_prepare_portable_folder_copies_configs_assets_and_exports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp) / "FC Auto Live BUY"
            app_dir.mkdir()
            build_windows_app.prepare_portable_folder(app_dir)
            self.assertTrue((app_dir / "configs/fixed_profiles/profile_registry.json").exists())
            self.assertTrue((app_dir / "configs/ocr_digit_templates").is_dir())
            self.assertTrue((app_dir / "configs/ui").is_dir())
            self.assertTrue((app_dir / "assets/icons/icon_auto_full.ico").exists())
            self.assertTrue((app_dir / "exports/logs").is_dir())
            self.assertTrue((app_dir / "exports/diagnostics").is_dir())
            self.assertTrue((app_dir / "exports/captures").is_dir())
            self.assertIn("Alt+S", (app_dir / "README_RUN.txt").read_text(encoding="utf-8"))

    def test_zip_contains_app_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app_dir = root / "dist" / "FC Auto Live BUY"
            app_dir.mkdir(parents=True)
            (app_dir / "FC Auto Live BUY.exe").write_text("stub", encoding="utf-8")
            archive = build_windows_app.create_zip(app_dir, root / "release", "FC Auto Live BUY")
            self.assertTrue(archive.exists())

    def test_build_script_source_does_not_use_shell_true(self) -> None:
        source = Path("scripts/build_windows_app.py").read_text(encoding="utf-8")
        self.assertNotIn("shell=True", source)


if __name__ == "__main__":
    unittest.main()
