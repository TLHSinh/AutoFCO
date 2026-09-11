from __future__ import annotations

import inspect
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.ui import calibration_panel as calibration_panel_module
from fc_auto.ui import main_window as main_window_module


PYSIDE_AVAILABLE = calibration_panel_module.PYSIDE_AVAILABLE and main_window_module.PYSIDE_AVAILABLE

if PYSIDE_AVAILABLE:
    from PySide6.QtWidgets import QApplication


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class CalibrationPanelTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def make_panel(self) -> calibration_panel_module.CalibrationPanel:
        return calibration_panel_module.CalibrationPanel()

    def test_calibration_panel_can_be_instantiated(self) -> None:
        panel = self.make_panel()

        self.assertEqual(panel.title(), "Screen Region Calibration")

    def test_default_mock_dry_run_indicator(self) -> None:
        panel = self.make_panel()

        self.assertIn("MOCK", panel.mode_label.text())
        self.assertIn("DRY-RUN", panel.mode_label.text())

    def test_required_favorite_region_codes_are_displayed(self) -> None:
        panel = self.make_panel()

        for code in ("R01", "R02", "R03", "R04", "R05"):
            self.assertIn(code, panel.region_codes())

    def test_required_buy_region_codes_are_displayed(self) -> None:
        panel = self.make_panel()

        for code in ("B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08"):
            self.assertIn(code, panel.region_codes())

    def test_required_sell_region_codes_are_displayed(self) -> None:
        panel = self.make_panel()

        for code in ("S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08"):
            self.assertIn(code, panel.region_codes())

    def test_region_table_and_filter_controls_are_removed(self) -> None:
        panel = self.make_panel()

        self.assertFalse(hasattr(panel, "region_table"))
        self.assertFalse(hasattr(panel, "region_heading"))
        self.assertFalse(hasattr(panel, "show_all_regions_checkbox"))

    def test_region_metadata_remains_available_without_a_visible_table(self) -> None:
        panel = self.make_panel()

        self.assertIn("R01", panel.region_codes())
        self.assertIn("B08", panel.region_codes())
        self.assertIn("S08", panel.region_codes())

    def test_summary_area_is_placeholder_preview(self) -> None:
        panel = self.make_panel()

        summary = panel.summary_area.toPlainText()

        self.assertIn("Current profile, OCR library, and registry details", summary)
        self.assertIn("no-click diagnostic script", summary)
        self.assertIn("no region files are modified", summary)

    def test_refresh_reload_is_read_only_and_preserves_rows(self) -> None:
        panel = self.make_panel()
        before_codes = panel.region_codes()

        panel.refresh_button.click()

        self.assertEqual(panel.region_codes(), before_codes)
        self.assertIn("no-click diagnostic script", panel.summary_area.toPlainText())

    def test_technical_details_are_collapsed_by_default(self) -> None:
        panel = self.make_panel()

        self.assertFalse(panel.technical_card.is_expanded)

    def test_vietnamese_calibration_labels_are_user_facing(self) -> None:
        panel = self.make_panel()
        panel.retranslate_ui("vi")

        self.assertEqual(panel.title(), "Hiệu chỉnh vùng màn hình")
        self.assertEqual(panel.capture_buy_button.text(), "Chụp cửa sổ BUY")
        self.assertEqual(panel.capture_sell_button.text(), "Chụp cửa sổ SELL")

    def test_capture_actions_include_favorite_buy_sell_and_folder(self) -> None:
        panel = self.make_panel()

        self.assertEqual(
            panel.capture_grid.widgets,
            [
                panel.capture_favorite_button,
                panel.capture_buy_button,
                panel.capture_sell_button,
                panel.open_capture_folder_button,
            ],
        )
        self.assertTrue(panel.capture_sell_button.accessibleName())
        self.assertIn("without clicking", panel.capture_sell_button.accessibleDescription())


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class MainWindowCalibrationPanelTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_main_window_integrates_calibration_panel(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        self.assertTrue(hasattr(window, "calibration_panel"))
        self.assertIn("R01", window.calibration_panel.region_codes())
        self.assertIn("B08", window.calibration_panel.region_codes())
        self.assertIn("S08", window.calibration_panel.region_codes())

    def test_sell_capture_button_delegates_to_sell_capture_command(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        with patch.object(window, "_run_capture") as run_capture:
            window.calibration_panel.capture_sell_button.click()

        run_capture.assert_called_once_with("sell")


class CalibrationPanelSourceTests(unittest.TestCase):
    def test_no_real_automation_or_capture_dependencies_are_used(self) -> None:
        source = inspect.getsource(calibration_panel_module)

        forbidden_terms = [
            "pyautogui",
            "pynput",
            "mouse_controller",
            "keyboard_controller",
            "ocr_service",
            "paddle",
            "tesseract",
            "screen_capture",
            "action_executor",
            "template_matcher",
            "popup_detector",
            "mss",
            "cv2",
        ]
        for term in forbidden_terms:
            self.assertNotIn(term, source)


if __name__ == "__main__":
    unittest.main()
