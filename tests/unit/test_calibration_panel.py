from __future__ import annotations

import inspect
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.domain.enums import ActionType
from fc_auto.ui import calibration_panel as calibration_panel_module
from fc_auto.ui import main_window as main_window_module
from test_main_window import FakeWorkflowEngine, make_result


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

    def test_default_table_prioritizes_buy_regions(self) -> None:
        panel = self.make_panel()

        table_text = self._table_text(panel)

        self.assertIn("favorite_list_area", table_text)
        self.assertIn("max_price_region", table_text)
        self.assertIn("BUY pending-order table", table_text)
        self.assertNotIn("sell_order_table", table_text)
        self.assertNotIn("success_popup", table_text)

    def test_all_technical_regions_are_opt_in(self) -> None:
        panel = self.make_panel()
        panel.show_all_regions_checkbox.setChecked(True)

        table_text = self._table_text(panel)

        self.assertIn("sell_order_table", table_text)
        self.assertIn("success_popup", table_text)
        self.assertIn("error_popup", table_text)

    def test_sell_rows_remain_in_backend_data_when_filtered(self) -> None:
        panel = self.make_panel()

        self.assertIn("S08", panel.region_codes())
        self.assertNotIn("S08", [row.code for row in panel.visible_rows()])

    def test_summary_area_is_placeholder_preview(self) -> None:
        panel = self.make_panel()

        summary = panel.summary_area.toPlainText()

        self.assertIn("Fixed-profile calibration reference", summary)
        self.assertIn("no-click diagnostic script", summary)
        self.assertIn("no region files are modified", summary)

    def test_refresh_reload_is_read_only_and_preserves_rows(self) -> None:
        panel = self.make_panel()
        before_codes = panel.region_codes()
        before_row_count = panel.region_table.rowCount()

        panel.refresh_button.click()

        self.assertEqual(panel.region_codes(), before_codes)
        self.assertEqual(panel.region_table.rowCount(), before_row_count)

    def test_technical_details_are_collapsed_by_default(self) -> None:
        panel = self.make_panel()

        self.assertFalse(panel.technical_card.is_expanded)

    def test_vietnamese_calibration_labels_are_user_facing(self) -> None:
        panel = self.make_panel()
        panel.retranslate_ui("vi")

        self.assertEqual(panel.title(), "Hiệu chỉnh vùng màn hình")
        self.assertEqual(panel.capture_buy_button.text(), "Chụp cửa sổ BUY")

    def _table_text(self, panel: calibration_panel_module.CalibrationPanel) -> str:
        values: list[str] = []
        for row_index in range(panel.region_table.rowCount()):
            for column_index in range(panel.region_table.columnCount()):
                item = panel.region_table.item(row_index, column_index)
                if item is not None:
                    values.append(item.text())
        return "\n".join(values)


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class MainWindowCalibrationPanelTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_main_window_integrates_calibration_panel(self) -> None:
        window = main_window_module.MainWindow(
            workflow_engine=FakeWorkflowEngine(make_result(ActionType.BUY))
        )

        self.assertTrue(hasattr(window, "calibration_panel"))
        self.assertIn("R01", window.calibration_panel.region_codes())
        self.assertIn("B08", window.calibration_panel.region_codes())
        self.assertIn("S08", window.calibration_panel.region_codes())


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
