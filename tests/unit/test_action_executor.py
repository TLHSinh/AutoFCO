from __future__ import annotations

from datetime import datetime, timezone
import importlib
import sys
import unittest

from fc_auto.automation.action_executor import ActionExecutor, ActionResult
from fc_auto.automation.keyboard_controller import KeyboardController
from fc_auto.automation.mouse_controller import MouseController
from fc_auto.automation.safety_controller import SafetyController
from fc_auto.domain.errors import ActionExecutorError, KeyboardControllerError, MouseControllerError


def fixed_now() -> datetime:
    return datetime(2026, 7, 8, 15, 0, 0, tzinfo=timezone.utc)


class FailingMouseController(MouseController):
    def click(self, *args: object, **kwargs: object) -> object:
        raise MouseControllerError("mouse failed")


class FailingKeyboardController(KeyboardController):
    def press(self, *args: object, **kwargs: object) -> object:
        raise KeyboardControllerError("keyboard failed")


class FakeSleeper:
    def __init__(self) -> None:
        self.calls: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


def make_executor(
    *,
    mouse_controller: MouseController | None = None,
    keyboard_controller: KeyboardController | None = None,
    safety_controller: SafetyController | None = None,
    sleeper: FakeSleeper | None = None,
) -> ActionExecutor:
    return ActionExecutor(
        mouse_controller=mouse_controller or MouseController(clock=fixed_now),
        keyboard_controller=keyboard_controller or KeyboardController(clock=fixed_now),
        safety_controller=safety_controller or SafetyController(clock=fixed_now),
        sleeper=sleeper or FakeSleeper(),
        clock=fixed_now,
    )


class ActionExecutorTests(unittest.TestCase):
    def test_create_action_executor_with_injected_controllers(self) -> None:
        mouse = MouseController(clock=fixed_now)
        keyboard = KeyboardController(clock=fixed_now)
        safety = SafetyController(clock=fixed_now)

        executor = ActionExecutor(
            mouse_controller=mouse,
            keyboard_controller=keyboard,
            safety_controller=safety,
            sleeper=FakeSleeper(),
            clock=fixed_now,
        )

        self.assertIs(executor.mouse_controller, mouse)
        self.assertIs(executor.keyboard_controller, keyboard)
        self.assertIs(executor.safety_controller, safety)

    def test_click_calls_mouse_controller_when_safety_allows(self) -> None:
        mouse = MouseController(clock=fixed_now)
        executor = make_executor(mouse_controller=mouse)

        result = executor.click(10, 20, button="left")

        self.assertEqual(mouse.actions[0].action, "click")
        self.assertEqual(mouse.actions[0].x, 10)
        self.assertEqual(mouse.actions[0].y, 20)
        self.assertTrue(result.success)
        self.assertTrue(result.dry_run)

    def test_move_to_calls_mouse_controller_when_safety_allows(self) -> None:
        mouse = MouseController(clock=fixed_now)
        executor = make_executor(mouse_controller=mouse)

        result = executor.move_to(10, 20)

        self.assertEqual(mouse.actions[0].action, "move_to")
        self.assertEqual(result.action, "move_to")

    def test_press_calls_keyboard_controller_when_safety_allows(self) -> None:
        keyboard = KeyboardController(clock=fixed_now)
        executor = make_executor(keyboard_controller=keyboard)

        result = executor.press("enter")

        self.assertEqual(keyboard.actions[0].action, "press")
        self.assertEqual(keyboard.actions[0].keys, ("enter",))
        self.assertEqual(result.action, "press")

    def test_hotkey_calls_keyboard_controller_when_safety_allows(self) -> None:
        keyboard = KeyboardController(clock=fixed_now)
        executor = make_executor(keyboard_controller=keyboard)

        result = executor.hotkey("ctrl", "a")

        self.assertEqual(keyboard.actions[0].action, "hotkey")
        self.assertEqual(keyboard.actions[0].keys, ("ctrl", "a"))
        self.assertEqual(result.action, "hotkey")

    def test_type_text_calls_keyboard_controller_when_safety_allows(self) -> None:
        keyboard = KeyboardController(clock=fixed_now)
        executor = make_executor(keyboard_controller=keyboard)

        result = executor.type_text("140000")

        self.assertEqual(keyboard.actions[0].action, "type_text")
        self.assertEqual(keyboard.actions[0].text, "140000")
        self.assertEqual(result.action, "type_text")

    def test_safety_denial_blocks_click(self) -> None:
        safety = SafetyController(clock=fixed_now)
        safety.stop()
        mouse = MouseController(clock=fixed_now)
        executor = make_executor(mouse_controller=mouse, safety_controller=safety)

        with self.assertRaisesRegex(ActionExecutorError, "blocked"):
            executor.click(10, 20)

        self.assertEqual(mouse.actions, ())

    def test_safety_denial_blocks_keyboard_action(self) -> None:
        safety = SafetyController(clock=fixed_now)
        safety.pause()
        keyboard = KeyboardController(clock=fixed_now)
        executor = make_executor(keyboard_controller=keyboard, safety_controller=safety)

        with self.assertRaisesRegex(ActionExecutorError, "blocked"):
            executor.press("enter")

        self.assertEqual(keyboard.actions, ())

    def test_mouse_controller_failure_raises_action_executor_error(self) -> None:
        executor = make_executor(mouse_controller=FailingMouseController(clock=fixed_now))

        with self.assertRaisesRegex(ActionExecutorError, "Mouse action click failed"):
            executor.click(10, 20)

    def test_keyboard_controller_failure_raises_action_executor_error(self) -> None:
        executor = make_executor(keyboard_controller=FailingKeyboardController(clock=fixed_now))

        with self.assertRaisesRegex(ActionExecutorError, "Keyboard action press failed"):
            executor.press("enter")

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        executor = make_executor()

        result = executor.click(10, 20, metadata=metadata)

        metadata["source"] = "changed"
        metadata["nested"]["value"] = 99
        result.metadata["nested"]["value"] = 2

        self.assertEqual(result.metadata["source"], "caller")
        self.assertEqual(metadata["nested"]["value"], 99)

    def test_delay_behavior_is_mockable_and_does_not_slow_tests(self) -> None:
        sleeper = FakeSleeper()
        executor = make_executor(sleeper=sleeper)

        result = executor.delay(0.25)

        self.assertEqual(sleeper.calls, [0.25])
        self.assertEqual(result.action, "delay")
        self.assertEqual(result.metadata["seconds"], 0.25)

    def test_delay_is_safety_guarded(self) -> None:
        safety = SafetyController(clock=fixed_now)
        safety.emergency_stop()
        sleeper = FakeSleeper()
        executor = make_executor(safety_controller=safety, sleeper=sleeper)

        with self.assertRaisesRegex(ActionExecutorError, "blocked"):
            executor.delay(0.25)

        self.assertEqual(sleeper.calls, [])

    def test_action_result_serializes_to_dict(self) -> None:
        result = make_executor().press("enter", metadata={"purpose": "unit"})

        data = result.to_dict()

        self.assertEqual(data["action"], "press")
        self.assertTrue(data["success"])
        self.assertFalse(data["blocked"])
        self.assertTrue(data["dry_run"])
        self.assertEqual(data["timestamp"], fixed_now().isoformat())
        self.assertEqual(data["metadata"]["purpose"], "unit")

    def test_no_real_mouse_or_keyboard_dependencies_are_required(self) -> None:
        module = importlib.import_module("fc_auto.automation.action_executor")

        self.assertIsNotNone(module.ActionExecutor)
        self.assertNotIn("pyautogui", sys.modules)


if __name__ == "__main__":
    unittest.main()
