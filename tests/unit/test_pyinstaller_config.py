from __future__ import annotations

import inspect
from pathlib import Path
import unittest

from fc_auto.ui import app as app_module


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = PROJECT_ROOT / "packaging" / "pyinstaller" / "fc_auto_mock.spec"
BUILD_SCRIPT_PATH = PROJECT_ROOT / "scripts" / "build_pyinstaller.py"


class PyInstallerConfigTests(unittest.TestCase):
    def test_spec_file_exists(self) -> None:
        self.assertTrue(SPEC_PATH.exists())

    def test_spec_points_to_mock_ui_entry_point(self) -> None:
        source = SPEC_PATH.read_text(encoding="utf-8")

        self.assertIn('"src"', source)
        self.assertIn('"fc_auto"', source)
        self.assertIn('"ui"', source)
        self.assertIn('"app.py"', source)
        self.assertIn("FC Auto Mock Dry Run", source)

    def test_spec_excludes_heavy_real_automation_and_ocr_dependencies(self) -> None:
        source = SPEC_PATH.read_text(encoding="utf-8")

        for package_name in ("paddleocr", "pytesseract", "pyautogui", "pynput", "cv2", "mss"):
            self.assertIn(f'"{package_name}"', source)

    def test_spec_does_not_bundle_reference_screenshots_or_templates(self) -> None:
        source = SPEC_PATH.read_text(encoding="utf-8")

        self.assertNotIn("assets/screenshots", source)
        self.assertNotIn("assets\\\\screenshots", source)
        self.assertNotIn("assets/templates", source)
        self.assertNotIn("assets\\\\templates", source)

    def test_build_script_exists_and_uses_pyinstaller_spec(self) -> None:
        source = BUILD_SCRIPT_PATH.read_text(encoding="utf-8")

        self.assertIn("PyInstaller", source)
        self.assertIn("fc_auto_mock.spec", source)
        self.assertIn("--noconfirm", source)
        self.assertIn("--clean", source)

    def test_mock_ui_entry_point_has_clear_app_name(self) -> None:
        self.assertEqual(app_module.APP_NAME, "FC Auto Mock Dry Run")
        self.assertTrue(callable(app_module.main))

    def test_mock_ui_entry_point_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = inspect.getsource(app_module)

        forbidden_terms = [
            "pyautogui",
            "pynput",
            "mouse_controller",
            "keyboard_controller",
            "ocr_service",
            "paddle",
            "tesseract",
            "screen_capture",
            "template_matcher",
            "popup_detector",
        ]
        for term in forbidden_terms:
            self.assertNotIn(term, source)


if __name__ == "__main__":
    unittest.main()
