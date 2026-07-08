from __future__ import annotations

from datetime import datetime, timezone
import importlib
import sys
import unittest

from fc_auto.automation.keyboard_controller import KeyboardActionResult, KeyboardController
from fc_auto.domain.errors import KeyboardControllerError


def fixed_now() -> datetime:
    return datetime(2026, 7, 8, 13, 30, 0, tzinfo=timezone.utc)


class FakeKeyboardBackend:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.presses: list[str] = []
        self.hotkeys: list[tuple[str, ...]] = []
        self.typed_text: list[str] = []

    def press(self, key: str) -> None:
        if self.error is not None:
            raise self.error
        self.presses.append(key)

    def hotkey(self, keys: tuple[str, ...]) -> None:
        if self.error is not None:
            raise self.error
        self.hotkeys.append(keys)

    def type_text(self, text: str) -> None:
        if self.error is not None:
            raise self.error
        self.typed_text.append(text)


class KeyboardControllerTests(unittest.TestCase):
    def test_create_keyboard_controller_in_dry_run_mode(self) -> None:
        controller = KeyboardController(clock=fixed_now)

        self.assertTrue(controller.dry_run)
        self.assertEqual(controller.actions, ())

    def test_dry_run_press_does_not_call_backend(self) -> None:
        backend = FakeKeyboardBackend()
        controller = KeyboardController(backend=backend, dry_run=True, clock=fixed_now)

        controller.press("enter")

        self.assertEqual(backend.presses, [])

    def test_dry_run_hotkey_does_not_call_backend(self) -> None:
        backend = FakeKeyboardBackend()
        controller = KeyboardController(backend=backend, dry_run=True, clock=fixed_now)

        controller.hotkey("ctrl", "a")

        self.assertEqual(backend.hotkeys, [])

    def test_dry_run_type_text_does_not_call_backend(self) -> None:
        backend = FakeKeyboardBackend()
        controller = KeyboardController(backend=backend, dry_run=True, clock=fixed_now)

        controller.type_text("140000")

        self.assertEqual(backend.typed_text, [])

    def test_dry_run_records_intended_actions(self) -> None:
        controller = KeyboardController(clock=fixed_now)

        press_result = controller.press(" Enter ", metadata={"purpose": "unit"})
        hotkey_result = controller.hotkey("CTRL", "a")
        type_result = controller.type_text("140000")

        self.assertIsInstance(press_result, KeyboardActionResult)
        self.assertEqual(len(controller.actions), 3)
        self.assertEqual(press_result.action, "press")
        self.assertEqual(press_result.keys, ("enter",))
        self.assertEqual(hotkey_result.action, "hotkey")
        self.assertEqual(hotkey_result.keys, ("ctrl", "a"))
        self.assertEqual(type_result.action, "type_text")
        self.assertEqual(type_result.text, "140000")

    def test_fake_backend_press_is_called_when_dry_run_false(self) -> None:
        backend = FakeKeyboardBackend()
        controller = KeyboardController(backend=backend, dry_run=False, clock=fixed_now)

        result = controller.press("enter")

        self.assertEqual(backend.presses, ["enter"])
        self.assertFalse(result.dry_run)

    def test_fake_backend_hotkey_is_called_when_dry_run_false(self) -> None:
        backend = FakeKeyboardBackend()
        controller = KeyboardController(backend=backend, dry_run=False, clock=fixed_now)

        result = controller.hotkey("ctrl", "a")

        self.assertEqual(backend.hotkeys, [("ctrl", "a")])
        self.assertFalse(result.dry_run)

    def test_fake_backend_type_text_is_called_when_dry_run_false(self) -> None:
        backend = FakeKeyboardBackend()
        controller = KeyboardController(backend=backend, dry_run=False, clock=fixed_now)

        result = controller.type_text("140000")

        self.assertEqual(backend.typed_text, ["140000"])
        self.assertFalse(result.dry_run)

    def test_empty_key_is_rejected(self) -> None:
        controller = KeyboardController(clock=fixed_now)

        with self.assertRaisesRegex(KeyboardControllerError, "key"):
            controller.press(" ")

    def test_empty_hotkey_list_is_rejected(self) -> None:
        controller = KeyboardController(clock=fixed_now)

        with self.assertRaisesRegex(KeyboardControllerError, "hotkey"):
            controller.hotkey()

    def test_backend_failure_raises_keyboard_controller_error(self) -> None:
        controller = KeyboardController(
            backend=FakeKeyboardBackend(error=RuntimeError("backend down")),
            dry_run=False,
            clock=fixed_now,
        )

        with self.assertRaisesRegex(KeyboardControllerError, "Keyboard press failed"):
            controller.press("enter")

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        controller = KeyboardController(clock=fixed_now)

        result = controller.press("enter", metadata=metadata)

        metadata["source"] = "changed"
        metadata["nested"]["value"] = 99
        result.metadata["nested"]["value"] = 2

        self.assertEqual(result.metadata["source"], "caller")
        self.assertEqual(metadata["nested"]["value"], 99)

    def test_module_import_does_not_require_pyautogui(self) -> None:
        module = importlib.import_module("fc_auto.automation.keyboard_controller")

        self.assertIsNotNone(module.KeyboardController)
        self.assertNotIn("pyautogui", sys.modules)

    def test_dry_run_false_without_backend_is_rejected(self) -> None:
        controller = KeyboardController(dry_run=False, clock=fixed_now)

        with self.assertRaisesRegex(KeyboardControllerError, "injected backend"):
            controller.type_text("140000")

    def test_action_result_serializes_to_dict(self) -> None:
        result = KeyboardController(clock=fixed_now).hotkey(
            "ctrl",
            "a",
            metadata={"purpose": "unit"},
        )

        data = result.to_dict()

        self.assertEqual(data["action"], "hotkey")
        self.assertEqual(data["keys"], ["ctrl", "a"])
        self.assertIsNone(data["text"])
        self.assertEqual(data["timestamp"], fixed_now().isoformat())
        self.assertEqual(data["metadata"], {"purpose": "unit"})


if __name__ == "__main__":
    unittest.main()
