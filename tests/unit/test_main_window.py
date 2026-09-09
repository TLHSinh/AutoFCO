from __future__ import annotations

import inspect
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.ui import main_window as main_window_module
from fc_auto.ui.settings_store import SettingsStore


PYSIDE_AVAILABLE = main_window_module.PYSIDE_AVAILABLE

if PYSIDE_AVAILABLE:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class MainWindowTests(unittest.TestCase):
    """Presentation contracts for the rebuilt live BUY desktop UI."""

    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def make_window(self, *, admin: bool = True) -> main_window_module.MainWindow:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return main_window_module.MainWindow(
            settings_store=SettingsStore(Path(temp.name) / "settings.json"),
            admin_checker=lambda: admin,
        )

    def test_main_window_uses_new_live_buy_identity(self) -> None:
        window = self.make_window()

        self.assertEqual(window.windowTitle(), "FC Auto Live BUY")
        self.assertEqual(window.app_header.title_label.text(), "FC Auto Live BUY")

    def test_main_window_keeps_five_operational_tabs(self) -> None:
        window = self.make_window()
        window.apply_language("vi")

        names = [window.tabs.tabText(index) for index in range(window.tabs.count())]

        self.assertEqual(names, ["Chạy", "Chẩn đoán", "Hiệu chỉnh", "Nhật ký", "Cài đặt"])

    def test_legacy_mock_widgets_are_not_created(self) -> None:
        window = self.make_window()

        for name in (
            "config_panel", "control_panel", "status_panel", "log_panel",
            "plan_preview_panel", "workflow_type_combo", "start_button", "pause_button",
        ):
            self.assertFalse(hasattr(window, name), name)

    def test_buy_configuration_and_all_live_actions_remain_available(self) -> None:
        window = self.make_window()

        self.assertEqual(window.live_config_panel.favorite_row_input.minimum(), 1)
        self.assertEqual(window.live_config_panel.favorite_row_input.maximum(), 14)
        self.assertIsNotNone(window.live_config_panel.reset_start_time)
        self.assertIsNotNone(window.live_config_panel.reset_end_time)
        self.assertIsNotNone(window.live_control_panel.monitor_button)
        self.assertIsNotNone(window.live_control_panel.execute_button)
        self.assertIsNotNone(window.live_control_panel.stop_live_button)
        self.assertIsNotNone(window.live_control_panel.emergency_stop_live_button)

    def test_execute_tokens_are_policy_status_not_editable_inputs(self) -> None:
        window = self.make_window()

        self.assertFalse(hasattr(window.live_control_panel, "confirm_token_input"))
        self.assertFalse(hasattr(window.live_control_panel, "trusted_click_token_input"))
        self.assertIn("Token submit", window.live_control_panel.submit_token_status_label.text())

    def test_runtime_log_mirrors_normal_and_error_output(self) -> None:
        window = self.make_window()

        window._on_process_stdout("INFO workflow started\n")
        window._on_process_stderr("ERROR test failure\n")

        text = window.run_view.run_console.toPlainText()
        self.assertIn("workflow started", text)
        self.assertIn("test failure", text)
        self.assertIn("test failure", window.live_log_panel.live_log.toPlainText())

    def test_runtime_log_views_have_bounded_ui_documents(self) -> None:
        window = self.make_window()

        self.assertEqual(window.run_view.run_console.document().maximumBlockCount(), 4000)
        self.assertEqual(window.live_log_panel.live_log.document().maximumBlockCount(), 4000)

    def test_long_runtime_output_is_bounded_in_both_ui_views(self) -> None:
        window = self.make_window()
        output = "".join(f"INFO iteration {index}\n" for index in range(4500))

        window._on_process_stdout(output)

        self.assertLessEqual(window.run_view.run_console.document().blockCount(), 4000)
        self.assertLessEqual(window.live_log_panel.live_log.document().blockCount(), 4000)

    def test_runtime_timer_stops_for_success_error_and_timeout(self) -> None:
        window = self.make_window()
        for terminal in ("FINISHED", "FAILED", "BLOCKED"):
            window._set_runtime_stage("PREPARING", start=True)
            self.assertTrue(window._runtime_timer.isActive())
            window._set_runtime_stage(terminal, terminal=True)
            self.assertFalse(window._runtime_timer.isActive())

    def test_run_button_states_prevent_duplicate_live_start(self) -> None:
        window = self.make_window()

        window._set_runtime_stage("PREPARING", start=True)
        self.assertFalse(window.live_control_panel.execute_button.isEnabled())
        window._set_runtime_stage("EXECUTING_BUY")
        self.assertEqual(window.live_control_panel.execute_button.property("runtimeState"), "executing")
        window._set_runtime_stage("FINISHED", terminal=True)
        self.assertEqual(window.live_control_panel.execute_button.property("runtimeState"), "idle")

    def test_rebuilt_run_workspace_reflows_without_horizontal_scroll(self) -> None:
        window = self.make_window()

        for width in (300, 320, 360, 480, 760, 1000):
            window.resize(width, 620)
            window._reflow_run_layout(width)
            self._app.processEvents()
            self.assertEqual(
                window.run_view.horizontalScrollBarPolicy(),
                Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
            )


class MainWindowSourceTests(unittest.TestCase):
    def test_no_real_automation_or_capture_dependencies_are_used(self) -> None:
        source = inspect.getsource(main_window_module).lower()
        for forbidden in (
            "pyautogui", "pynput", "mouse_controller", "keyboard_controller",
            "ocr_service", "paddle", "tesseract", "screen_capture",
            "action_executor", "template_matcher", "shell=true",
        ):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
