from __future__ import annotations

import ast
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = PROJECT_ROOT / "src"
UNIT_TEST_ROOT = PROJECT_ROOT / "tests" / "unit"


def top_level_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    return imports


def import_matches(import_name: str, forbidden_name: str) -> bool:
    return import_name == forbidden_name or import_name.startswith(f"{forbidden_name}.")


class TestSuiteHardeningTests(unittest.TestCase):
    def assert_no_top_level_imports(self, path: Path, forbidden_imports: set[str]) -> None:
        actual_imports = top_level_imports(path)
        violations = sorted(
            actual
            for actual in actual_imports
            for forbidden in forbidden_imports
            if import_matches(actual, forbidden)
        )
        self.assertEqual(violations, [], f"{path} imports out-of-scope dependencies.")

    def test_mock_workflow_and_ui_modules_do_not_import_real_dependency_layers(self) -> None:
        modules_to_forbidden_imports = {
            "fc_auto/workflow/buy_workflow.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
                "fc_auto.automation.action_executor",
                "fc_auto.automation.keyboard_controller",
                "fc_auto.automation.mouse_controller",
                "fc_auto.capture.screen_capture_service",
                "fc_auto.ocr.ocr_service",
                "fc_auto.vision.popup_detector",
                "fc_auto.vision.template_matcher",
                "fc_auto.vision.ui_detector",
            },
            "fc_auto/workflow/sell_workflow.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
                "fc_auto.automation.action_executor",
                "fc_auto.automation.keyboard_controller",
                "fc_auto.automation.mouse_controller",
                "fc_auto.capture.screen_capture_service",
                "fc_auto.ocr.ocr_service",
                "fc_auto.vision.popup_detector",
                "fc_auto.vision.template_matcher",
                "fc_auto.vision.ui_detector",
            },
            "fc_auto/workflow/workflow_engine.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
                "fc_auto.automation.action_executor",
                "fc_auto.automation.keyboard_controller",
                "fc_auto.automation.mouse_controller",
                "fc_auto.capture.screen_capture_service",
                "fc_auto.ocr.ocr_service",
                "fc_auto.vision.popup_detector",
                "fc_auto.vision.template_matcher",
                "fc_auto.vision.ui_detector",
            },
            "fc_auto/ui/main_window.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
                "fc_auto.automation.action_executor",
                "fc_auto.automation.keyboard_controller",
                "fc_auto.automation.mouse_controller",
                "fc_auto.capture",
                "fc_auto.ocr",
                "fc_auto.vision",
            },
            "fc_auto/ui/config_panel.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
                "fc_auto.automation",
                "fc_auto.capture",
                "fc_auto.ocr",
                "fc_auto.vision",
                "fc_auto.workflow",
            },
            "fc_auto/ui/control_panel.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
                "fc_auto.automation",
                "fc_auto.capture",
                "fc_auto.ocr",
                "fc_auto.vision",
                "fc_auto.workflow",
            },
            "fc_auto/ui/log_panel.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
                "fc_auto.automation",
                "fc_auto.capture",
                "fc_auto.ocr",
                "fc_auto.vision",
            },
            "fc_auto/ui/status_panel.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
                "fc_auto.automation",
                "fc_auto.capture",
                "fc_auto.ocr",
                "fc_auto.vision",
            },
            "fc_auto/ui/calibration_panel.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
                "fc_auto.automation",
                "fc_auto.capture",
                "fc_auto.ocr",
                "fc_auto.vision",
                "fc_auto.workflow",
            },
            "fc_auto/ui/live_buy_command_builder.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
                "fc_auto.automation",
                "fc_auto.capture",
                "fc_auto.ocr",
                "fc_auto.workflow",
            },
            "fc_auto/ui/live_buy_process_runner.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
                "fc_auto.automation",
                "fc_auto.capture",
                "fc_auto.ocr",
                "fc_auto.workflow",
            },
            "fc_auto/ui/live_buy_event_parser.py": {
                "fc_auto.automation",
                "fc_auto.capture",
                "fc_auto.ocr",
                "fc_auto.workflow",
            },
        }

        for relative_path, forbidden_imports in modules_to_forbidden_imports.items():
            with self.subTest(module=relative_path):
                self.assert_no_top_level_imports(SRC_ROOT / relative_path, forbidden_imports)

    def test_heavy_external_dependencies_are_not_imported_at_module_import_time(self) -> None:
        modules_to_forbidden_imports = {
            "fc_auto/automation/mouse_controller.py": {"pyautogui", "pynput"},
            "fc_auto/automation/keyboard_controller.py": {"pyautogui", "pynput"},
            "fc_auto/automation/hotkey_listener.py": {"keyboard", "pynput"},
            "fc_auto/automation/action_executor.py": {"pyautogui", "pynput"},
            "fc_auto/capture/screen_capture_service.py": {"mss"},
            "fc_auto/ocr/paddle_ocr_engine.py": {"numpy", "paddleocr"},
            "fc_auto/ocr/tesseract_engine.py": {"numpy", "pytesseract"},
            "fc_auto/safety/click_permission.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
            },
            "fc_auto/safety/focus_guard.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
            },
            "fc_auto/safety/region_guard.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
            },
            "fc_auto/safety/safety_policy.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
            },
            "fc_auto/vision/template_matcher.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
            },
            "fc_auto/vision/ui_detector.py": {
                "cv2",
                "mss",
                "paddleocr",
                "pyautogui",
                "pynput",
                "pytesseract",
            },
        }

        for relative_path, forbidden_imports in modules_to_forbidden_imports.items():
            with self.subTest(module=relative_path):
                self.assert_no_top_level_imports(SRC_ROOT / relative_path, forbidden_imports)

    def test_unit_tests_do_not_require_real_ui_automation_or_ocr_dependencies(self) -> None:
        forbidden_imports = {"cv2", "mss", "paddleocr", "pyautogui", "pynput", "pytesseract"}
        for test_file in UNIT_TEST_ROOT.glob("test_*.py"):
            with self.subTest(test_file=test_file.name):
                self.assert_no_top_level_imports(test_file, forbidden_imports)

    def test_ui_tests_keep_pyside_skip_guards(self) -> None:
        ui_test_files = [
            "test_calibration_panel.py",
            "test_config_panel.py",
            "test_control_panel.py",
            "test_log_panel.py",
            "test_main_window.py",
            "test_status_panel.py",
        ]

        for file_name in ui_test_files:
            source = (UNIT_TEST_ROOT / file_name).read_text(encoding="utf-8")
            with self.subTest(test_file=file_name):
                self.assertIn("PYSIDE_AVAILABLE", source)
                self.assertIn("skipUnless(PYSIDE_AVAILABLE", source)
                self.assertIn('QT_QPA_PLATFORM", "offscreen"', source)

    def test_future_ticket_placeholder_modules_remain_unimplemented(self) -> None:
        placeholder_modules = [
            "fc_auto/ocr/ocr_preprocessor.py",
            "fc_auto/rules/price_rules.py",
            "fc_auto/rules/retry_rules.py",
            "fc_auto/rules/rule_engine.py",
            "fc_auto/rules/success_rules.py",
            "fc_auto/rules/ui_state_rules.py",
            "fc_auto/vision/popup_detector.py",
        ]

        for relative_path in placeholder_modules:
            path = SRC_ROOT / relative_path
            with self.subTest(module=relative_path):
                self.assertTrue(path.exists())
                self.assertEqual(path.read_text(encoding="utf-8"), "")


if __name__ == "__main__":
    unittest.main()
