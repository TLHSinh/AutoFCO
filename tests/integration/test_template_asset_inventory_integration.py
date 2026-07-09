from pathlib import Path
import inspect
import unittest

from fc_auto.assets import template_asset_inventory as inventory_module
from fc_auto.assets.template_asset_inventory import TemplateAssetInventory


class TemplateAssetInventoryIntegrationTests(unittest.TestCase):
    def test_project_template_folder_is_inspected_read_only(self) -> None:
        inventory = TemplateAssetInventory()
        before_stats = _file_stats(Path("assets/templates/fc_online"))

        report = inventory.inspect()

        after_stats = _file_stats(Path("assets/templates/fc_online"))
        self.assertEqual(before_stats, after_stats)
        self.assertEqual("assets\\templates\\fc_online", report.base_dir)
        self.assertIn(report.status, {"ready", "incomplete"})

    def test_project_inventory_reports_current_readiness_without_modifying_files(self) -> None:
        report = TemplateAssetInventory().inspect()

        expected_template_count = 23
        self.assertEqual(expected_template_count, len(report.templates))
        self.assertIn(report.status, {"ready", "incomplete"})
        if report.ready:
            self.assertEqual((), report.missing_required())
        else:
            self.assertEqual("incomplete", report.status)
            self.assertTrue(report.missing_required())

    def test_project_popup_templates_are_optional_future_assets(self) -> None:
        report = TemplateAssetInventory().inspect()
        popup_reports = {
            item.filename: item for item in report.templates if item.filename in {"success_popup.png", "error_popup.png"}
        }

        self.assertEqual({"success_popup.png", "error_popup.png"}, set(popup_reports))
        self.assertTrue(all(item.group == "popup" for item in popup_reports.values()))
        self.assertTrue(all(not item.required for item in popup_reports.values()))

    def test_project_inventory_mentions_unexpected_existing_files(self) -> None:
        inventory = TemplateAssetInventory()
        report = inventory.inspect()
        expected_names = {template.filename for template in inventory.expected_templates}

        for filename in report.unexpected_files:
            with self.subTest(filename=filename):
                self.assertNotIn(filename, expected_names)
                self.assertTrue(Path("assets/templates/fc_online", filename).exists())

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = inspect.getsource(inventory_module)
        forbidden_imports = [
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "cv2",
            "ActionExecutor",
            "template_matcher",
            "popup_detector",
            "subprocess",
            "socket",
            "ctypes",
        ]
        for forbidden in forbidden_imports:
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)


def _file_stats(directory: Path) -> dict[str, tuple[int, int]]:
    return {
        path.name: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in directory.iterdir()
        if path.is_file()
    }


if __name__ == "__main__":
    unittest.main()
