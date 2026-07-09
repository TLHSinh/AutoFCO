from __future__ import annotations

from datetime import datetime, timezone
import unittest

from fc_auto.automation.action_executor import ActionExecutor
from fc_auto.automation.keyboard_controller import KeyboardController
from fc_auto.automation.mouse_controller import MouseController
from fc_auto.automation.safety_controller import SafetyController
from fc_auto.domain.errors import ActionExecutorError


def fixed_now() -> datetime:
    return datetime(2026, 7, 9, 9, 0, 0, tzinfo=timezone.utc)


class FakeMouseBackend:
    def __init__(self) -> None:
        self.moves: list[tuple[int, int]] = []
        self.clicks: list[tuple[int, int, str]] = []

    def move_to(self, x: int, y: int) -> None:
        self.moves.append((x, y))

    def click(self, x: int, y: int, button: str) -> None:
        self.clicks.append((x, y, button))


class FakeKeyboardBackend:
    def __init__(self) -> None:
        self.pressed: list[str] = []
        self.hotkeys: list[tuple[str, ...]] = []
        self.typed: list[str] = []

    def press(self, key: str) -> None:
        self.pressed.append(key)

    def hotkey(self, keys: tuple[str, ...]) -> None:
        self.hotkeys.append(keys)

    def type_text(self, text: str) -> None:
        self.typed.append(text)


class FakeSleeper:
    def __init__(self) -> None:
        self.calls: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


def make_executor(
    *,
    safety_controller: SafetyController | None = None,
    mouse_backend: FakeMouseBackend | None = None,
    keyboard_backend: FakeKeyboardBackend | None = None,
    sleeper: FakeSleeper | None = None,
) -> tuple[ActionExecutor, FakeMouseBackend, FakeKeyboardBackend, FakeSleeper]:
    mouse_backend = mouse_backend or FakeMouseBackend()
    keyboard_backend = keyboard_backend or FakeKeyboardBackend()
    sleeper = sleeper or FakeSleeper()
    executor = ActionExecutor(
        mouse_controller=MouseController(backend=mouse_backend, dry_run=False, clock=fixed_now),
        keyboard_controller=KeyboardController(
            backend=keyboard_backend,
            dry_run=False,
            clock=fixed_now,
        ),
        safety_controller=safety_controller or SafetyController(clock=fixed_now),
        sleeper=sleeper,
        clock=fixed_now,
    )
    return executor, mouse_backend, keyboard_backend, sleeper


class AutomationSafetyIntegrationTests(unittest.TestCase):
    def test_safety_allowed_actions_delegate_to_injected_fake_backends(self) -> None:
        executor, mouse_backend, keyboard_backend, sleeper = make_executor()

        click_result = executor.click(10, 20, metadata={"region": "buy_button"})
        press_result = executor.press("enter")
        delay_result = executor.delay(0.05)

        self.assertEqual(mouse_backend.clicks, [(10, 20, "left")])
        self.assertEqual(keyboard_backend.pressed, ["enter"])
        self.assertEqual(sleeper.calls, [0.05])
        self.assertFalse(click_result.dry_run)
        self.assertFalse(press_result.dry_run)
        self.assertIsNone(delay_result.dry_run)

    def test_safety_denial_blocks_actions_before_any_backend_call(self) -> None:
        safety = SafetyController(clock=fixed_now)
        safety.emergency_stop(metadata={"source": "integration"})
        executor, mouse_backend, keyboard_backend, sleeper = make_executor(safety_controller=safety)

        with self.assertRaisesRegex(ActionExecutorError, "blocked"):
            executor.click(10, 20)
        with self.assertRaisesRegex(ActionExecutorError, "blocked"):
            executor.type_text("140000")
        with self.assertRaisesRegex(ActionExecutorError, "blocked"):
            executor.delay(0.05)

        self.assertEqual(mouse_backend.clicks, [])
        self.assertEqual(keyboard_backend.typed, [])
        self.assertEqual(sleeper.calls, [])


if __name__ == "__main__":
    unittest.main()
