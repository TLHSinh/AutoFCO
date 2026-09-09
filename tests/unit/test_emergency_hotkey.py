from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
from pathlib import Path
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fc_auto.ui import emergency_hotkey as hotkey_module


PYSIDE_AVAILABLE = hotkey_module.PYSIDE_AVAILABLE
if PYSIDE_AVAILABLE:
    from PySide6.QtWidgets import QApplication, QWidget


class HotkeyParsingTests(unittest.TestCase):
    def test_parse_alt_s(self) -> None:
        parsed = hotkey_module.parse_hotkey("Alt+S")
        self.assertEqual(parsed.text, "Alt+S")
        self.assertEqual(parsed.virtual_key, ord("S"))

    def test_parse_rejects_key_without_modifier(self) -> None:
        with self.assertRaises(ValueError):
            hotkey_module.parse_hotkey("S")


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed in this environment.")
class EmergencyHotkeyManagerTests(unittest.TestCase):
    _app = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_registration_success_emits_registered_event(self) -> None:
        registrar = FakeRegistrar(ok=True)
        parent = QWidget()
        manager = hotkey_module.EmergencyHotkeyManager(parent, registrar=registrar)
        seen: list[str] = []
        manager.registered.connect(seen.append)

        self.assertTrue(manager.register_global())

        self.assertEqual(seen, ["Alt+S"])
        self.assertEqual(registrar.register_count, 1)

    def test_registration_failure_falls_back_without_triggering(self) -> None:
        registrar = FakeRegistrar(ok=False)
        parent = QWidget()
        manager = hotkey_module.EmergencyHotkeyManager(parent, registrar=registrar)
        failures: list[tuple[str, str]] = []
        manager.registration_failed.connect(lambda hotkey, reason: failures.append((hotkey, reason)))

        self.assertFalse(manager.register_global())

        self.assertEqual(failures[0][0], "Alt+S")
        self.assertIn("failed", failures[0][1].lower())

    def test_triggered_hotkey_emits_configured_text(self) -> None:
        parent = QWidget()
        manager = hotkey_module.EmergencyHotkeyManager(
            parent,
            hotkey="Ctrl+Alt+S",
            enable_global=False,
            registrar=FakeRegistrar(ok=True),
        )
        triggered: list[str] = []
        manager.triggered.connect(triggered.append)

        manager.trigger_for_test()

        self.assertEqual(triggered, ["Ctrl+Alt+S"])

    def test_windows_native_filter_handles_wm_hotkey_with_qt6_boolean_result(self) -> None:
        registrar = hotkey_module.WindowsGlobalHotkeyRegistrar()
        calls: list[str] = []
        registrar._registered = True
        registrar._callback = lambda: calls.append("triggered")
        message = ctypes.wintypes.MSG()
        message.message = hotkey_module.WM_HOTKEY
        message.wParam = registrar.hotkey_id

        handled = registrar.nativeEventFilter(
            b"windows_generic_MSG",
            ctypes.addressof(message),
        )

        self.assertIs(handled, True)
        self.assertEqual(calls, ["triggered"])
        registrar._registered = False
        registrar._callback = None

    def test_source_does_not_use_low_level_keyboard_hooks(self) -> None:
        text = Path("src/fc_auto/ui/emergency_hotkey.py").read_text(encoding="utf-8").lower()
        self.assertNotIn("setwindowshookex", text)
        self.assertNotIn("pynput", text)
        self.assertNotIn("keyboard_controller", text)
        self.assertNotIn("pyautogui", text)


class FakeRegistrar:
    def __init__(self, *, ok: bool) -> None:
        self.ok = ok
        self.register_count = 0
        self.unregister_count = 0

    def register(self, hotkey: hotkey_module.ParsedHotkey, callback: object) -> bool:
        self.register_count += 1
        return self.ok

    def unregister(self) -> None:
        self.unregister_count += 1


if __name__ == "__main__":
    unittest.main()
