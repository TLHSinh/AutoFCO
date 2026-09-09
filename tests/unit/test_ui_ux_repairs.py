from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.ui import emergency_hotkey as hotkey_module
from fc_auto.ui import main_window as main_window_module
from fc_auto.ui.advanced_settings_metadata import ADVANCED_SETTINGS
from fc_auto.ui.live_buy_models import LiveBuyUiConfig
from fc_auto.ui.theme import THEME_IDS, build_app_stylesheet


PYSIDE_AVAILABLE = main_window_module.PYSIDE_AVAILABLE
if PYSIDE_AVAILABLE:
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractSpinBox, QApplication, QLineEdit, QWidget


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class UiUxRepairTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_numeric_wheel_is_ignored_even_when_field_has_focus(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        field = window.live_config_panel.after_open_input
        field.setValue(500)
        field.setFocus()
        event = QWheelEvent(
            QPointF(5, 5),
            QPointF(5, 5),
            QPoint(0, 0),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.ScrollUpdate,
            False,
        )

        QApplication.sendEvent(field, event)

        self.assertEqual(field.value(), 500)
        self.assertFalse(event.isAccepted())

    def test_combo_wheel_is_ignored_even_when_field_has_focus(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        field = window.theme_combo
        field.setCurrentIndex(0)
        field.setFocus()
        event = QWheelEvent(
            QPointF(5, 5),
            QPointF(5, 5),
            QPoint(0, 0),
            QPoint(0, -120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.ScrollUpdate,
            False,
        )

        QApplication.sendEvent(field, event)

        self.assertEqual(field.currentIndex(), 0)
        self.assertFalse(event.isAccepted())

    def test_numeric_inputs_use_visible_plus_minus_stepper(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)

        self.assertEqual(
            window.live_config_panel.after_open_input.buttonSymbols(),
            QAbstractSpinBox.ButtonSymbols.PlusMinus,
        )
        stylesheet = build_app_stylesheet("soft_light")
        self.assertIn("width: 24px", stylesheet)
        self.assertIn("QSpinBox::up-button:hover", stylesheet)

    def test_execute_acknowledgement_row_does_not_use_surface_alt_background(self) -> None:
        stylesheet = build_app_stylesheet("soft_light")

        self.assertIn("QWidget#acknowledgementRow", stylesheet)
        self.assertIn("QWidget#acknowledgementRow {\n        background: transparent;", stylesheet)

    def test_advanced_metadata_drives_labels_tooltips_and_units(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        panel = window.live_config_panel
        label = panel.advanced_setting_labels["after_open_click_ms"]

        self.assertIn("ⓘ", label.text())
        self.assertIn("--after-open-click-ms", label.toolTip())
        self.assertIn("Đơn vị: ms", label.toolTip())
        self.assertEqual(panel.after_open_input.suffix(), " ms")
        self.assertIn("submit_fast_skip_confirm_button_ready", ADVANCED_SETTINGS)

        window.apply_language("en")
        self.assertIn("Delay After Opening BUY", label.text())
        self.assertIn("Unit: ms", label.toolTip())

    def test_invalid_ratio_and_equal_reset_window_are_not_silently_corrected(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        panel = window.live_config_panel
        panel.reset_ratio_min_input.setValue(2.0)
        panel.reset_ratio_max_input.setValue(1.0)

        with self.assertRaisesRegex(ValueError, "Tỷ lệ reset"):
            panel.collect_live_config(LiveBuyUiConfig())
        self.assertEqual(panel.reset_ratio_min_input.property("validationState"), "error")

        panel.reset_ratio_min_input.setValue(0.7)
        panel.reset_start_time.setTime(panel.reset_end_time.time())
        with self.assertRaisesRegex(ValueError, "khác nhau"):
            panel.collect_live_config(LiveBuyUiConfig())

    def test_execute_safety_uses_one_ui_ack_for_both_internal_preflight_checks(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        control = window.live_control_panel

        self.assertIs(control.execute_ack_checkbox, control.submit_fast_skip_ack_checkbox)
        self.assertEqual(len(window.run_view.ack_state_labels), 1)
        control.execute_ack_checkbox.setChecked(True)
        result = window._build_smart_execute_early_preflight(
            window._collect_live_config()
        )
        self.assertEqual([check.result for check in result.checks[-2:]], ["PASS", "PASS"])

    def test_one_execute_ack_still_generates_both_tokens_and_arming(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        config = window._collect_live_config()
        config.allow_submit_buy = True
        command = window.command_builder.execute_buy(config)
        joined = " ".join(command.as_list())

        self.assertIn("CONFIRM_SINGLE_BUY", joined)
        self.assertIn("TRUST_BUY_MAX_PRICE_CLICK", joined)
        self.assertEqual(command.arming_phrase, "ARM SINGLE BUY")

    def test_alt_s_shortcut_is_window_scoped_and_not_repeating(self) -> None:
        parent = QWidget()
        manager = hotkey_module.EmergencyHotkeyManager(
            parent,
            enable_global=False,
            registrar=_FakeRegistrar(),
        )

        self.assertEqual(manager.shortcut.context(), Qt.ShortcutContext.WindowShortcut)
        self.assertFalse(manager.shortcut.autoRepeat())

    def test_alt_s_key_sequence_emits_when_application_is_focused(self) -> None:
        parent = QWidget()
        manager = hotkey_module.EmergencyHotkeyManager(
            parent,
            enable_global=False,
            registrar=_FakeRegistrar(),
        )
        triggered: list[str] = []
        manager.triggered.connect(triggered.append)
        parent.show()
        parent.activateWindow()
        parent.setFocus()
        self._app.processEvents()

        QTest.keyClick(parent, Qt.Key.Key_S, Qt.KeyboardModifier.AltModifier)
        self._app.processEvents()

        self.assertEqual(triggered, ["Alt+S"])

    def test_alt_s_is_suppressed_while_typing_and_debounced(self) -> None:
        parent = QWidget()
        edit = QLineEdit(parent)
        manager = hotkey_module.EmergencyHotkeyManager(
            parent,
            enable_global=False,
            registrar=_FakeRegistrar(),
        )
        triggered: list[str] = []
        suppressed: list[str] = []
        manager.triggered.connect(triggered.append)
        manager.suppressed.connect(lambda _hotkey, reason: suppressed.append(reason))
        parent.show()
        parent.activateWindow()
        edit.setFocus()
        self._app.processEvents()

        manager.trigger_for_test()
        self.assertEqual(triggered, [])
        self.assertIn("TEXT_INPUT_FOCUSED", suppressed)

        parent.setFocus()
        self._app.processEvents()
        manager.trigger_for_test()
        manager.trigger_for_test()
        self.assertEqual(triggered, ["Alt+S"])
        self.assertIn("DUPLICATE_OR_AUTO_REPEAT", suppressed)

    def test_only_light_and_dark_are_exposed(self) -> None:
        window = main_window_module.MainWindow(admin_checker=lambda: True)
        values = [window.theme_combo.itemData(i) for i in range(window.theme_combo.count())]

        self.assertEqual(THEME_IDS, ("soft_light", "graphite_dark"))
        self.assertEqual(values, list(THEME_IDS))


class _FakeRegistrar:
    def register(self, hotkey: object, callback: object) -> bool:
        return True

    def unregister(self) -> None:
        return None


if __name__ == "__main__":
    unittest.main()
