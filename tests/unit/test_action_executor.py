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
from fc_auto.safety.click_permission import ClickPermission
from fc_auto.safety.focus_guard import FocusGuard
from fc_auto.safety.region_guard import RegionGuard
from fc_auto.safety.safety_policy import SafetyDecisionCode, SafetyPolicy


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


class FakeFocusProvider:
    def __init__(self, focused: bool = True) -> None:
        self.focused = focused

    def is_focused(self, expected_target: str | None = None) -> bool:
        return self.focused


def make_click_permission(*, focused: bool = True) -> ClickPermission:
    return ClickPermission(
        safety_policy=SafetyPolicy(allowed_action_types=("click",)),
        focus_guard=FocusGuard(provider=FakeFocusProvider(focused)),
        region_guard=RegionGuard(
            {"buy_button": {"x": 10, "y": 20, "width": 100, "height": 50}}
        ),
    )


def make_executor(
    *,
    mouse_controller: MouseController | None = None,
    keyboard_controller: KeyboardController | None = None,
    safety_controller: SafetyController | None = None,
    sleeper: FakeSleeper | None = None,
    click_permission: ClickPermission | None = None,
    safety_policy: SafetyPolicy | None = None,
    require_safety_decisions: bool = False,
) -> ActionExecutor:
    return ActionExecutor(
        mouse_controller=mouse_controller or MouseController(clock=fixed_now),
        keyboard_controller=keyboard_controller or KeyboardController(clock=fixed_now),
        safety_controller=safety_controller or SafetyController(clock=fixed_now),
        sleeper=sleeper or FakeSleeper(),
        clock=fixed_now,
        click_permission=click_permission,
        safety_policy=safety_policy,
        require_safety_decisions=require_safety_decisions,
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

    def test_blocked_action_result_includes_safety_decision_metadata(self) -> None:
        safety = SafetyController(clock=fixed_now)
        safety.emergency_stop()
        mouse = MouseController(clock=fixed_now)
        executor = make_executor(mouse_controller=mouse, safety_controller=safety)

        with self.assertRaises(ActionExecutorError) as context:
            executor.click(10, 20)

        self.assertEqual(mouse.actions, ())
        self.assertIsInstance(context.exception.action_result, ActionResult)
        action_result = context.exception.action_result
        assert isinstance(action_result, ActionResult)
        self.assertTrue(action_result.blocked)
        self.assertEqual(
            action_result.metadata["safety_decisions"][-1]["reason_code"],
            SafetyDecisionCode.SAFETY_STATE_BLOCKED.value,
        )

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

    def test_allows_safe_dry_run_click_with_click_permission(self) -> None:
        mouse = MouseController(clock=fixed_now)
        executor = make_executor(
            mouse_controller=mouse,
            click_permission=make_click_permission(),
            require_safety_decisions=True,
        )

        result = executor.click(
            50,
            40,
            region_id="buy_button",
            workflow_state="RUNNING",
        )

        self.assertEqual(mouse.actions[0].action, "click")
        self.assertTrue(result.success)
        self.assertTrue(result.dry_run)
        self.assertEqual(
            result.metadata["safety_decisions"][-1]["reason_code"],
            SafetyDecisionCode.ALLOWED.value,
        )

    def test_blocks_click_when_click_permission_denies_and_backend_not_called(self) -> None:
        mouse = MouseController(clock=fixed_now)
        executor = make_executor(
            mouse_controller=mouse,
            click_permission=make_click_permission(focused=False),
            require_safety_decisions=True,
        )

        with self.assertRaises(ActionExecutorError) as context:
            executor.click(
                50,
                40,
                region_id="buy_button",
                workflow_state="RUNNING",
            )

        self.assertEqual(mouse.actions, ())
        action_result = context.exception.action_result
        assert isinstance(action_result, ActionResult)
        self.assertTrue(action_result.blocked)
        self.assertEqual(
            action_result.metadata["safety_decisions"][-1]["reason_code"],
            SafetyDecisionCode.FOCUS_NOT_CONFIRMED.value,
        )

    def test_blocks_click_for_unknown_region(self) -> None:
        mouse = MouseController(clock=fixed_now)
        executor = make_executor(
            mouse_controller=mouse,
            click_permission=make_click_permission(),
            require_safety_decisions=True,
        )

        with self.assertRaises(ActionExecutorError) as context:
            executor.click(50, 40, region_id="missing", workflow_state="RUNNING")

        self.assertEqual(mouse.actions, ())
        action_result = context.exception.action_result
        assert isinstance(action_result, ActionResult)
        self.assertEqual(
            action_result.metadata["safety_decisions"][-1]["reason_code"],
            SafetyDecisionCode.REGION_MISSING.value,
        )

    def test_blocks_click_for_point_outside_allowed_region(self) -> None:
        mouse = MouseController(clock=fixed_now)
        executor = make_executor(
            mouse_controller=mouse,
            click_permission=make_click_permission(),
            require_safety_decisions=True,
        )

        with self.assertRaises(ActionExecutorError) as context:
            executor.click(500, 40, region_id="buy_button", workflow_state="RUNNING")

        self.assertEqual(mouse.actions, ())
        action_result = context.exception.action_result
        assert isinstance(action_result, ActionResult)
        self.assertEqual(
            action_result.metadata["safety_decisions"][-1]["reason_code"],
            SafetyDecisionCode.POINT_OUTSIDE_REGION.value,
        )

    def test_blocks_unknown_click_action_type(self) -> None:
        mouse = MouseController(clock=fixed_now)
        executor = make_executor(
            mouse_controller=mouse,
            click_permission=make_click_permission(),
            require_safety_decisions=True,
        )

        with self.assertRaises(ActionExecutorError) as context:
            executor.click(
                50,
                40,
                region_id="buy_button",
                workflow_state="RUNNING",
                action_type="drag",
            )

        self.assertEqual(mouse.actions, ())
        action_result = context.exception.action_result
        assert isinstance(action_result, ActionResult)
        self.assertEqual(
            action_result.metadata["safety_decisions"][-1]["reason_code"],
            SafetyDecisionCode.ACTION_TYPE_UNKNOWN.value,
        )

    def test_keyboard_action_is_gated_by_safety_policy(self) -> None:
        keyboard = KeyboardController(clock=fixed_now)
        executor = make_executor(
            keyboard_controller=keyboard,
            safety_policy=SafetyPolicy(allowed_action_types=("press",)),
            require_safety_decisions=True,
        )

        result = executor.press("enter")

        self.assertEqual(keyboard.actions[0].action, "press")
        self.assertEqual(
            result.metadata["safety_decisions"][-1]["reason_code"],
            SafetyDecisionCode.ALLOWED.value,
        )

    def test_keyboard_action_blocked_by_policy_does_not_call_backend(self) -> None:
        keyboard = KeyboardController(clock=fixed_now)
        executor = make_executor(
            keyboard_controller=keyboard,
            safety_policy=SafetyPolicy(allowed_action_types=("click",)),
            require_safety_decisions=True,
        )

        with self.assertRaises(ActionExecutorError) as context:
            executor.press("enter")

        self.assertEqual(keyboard.actions, ())
        action_result = context.exception.action_result
        assert isinstance(action_result, ActionResult)
        self.assertEqual(
            action_result.metadata["safety_decisions"][-1]["reason_code"],
            SafetyDecisionCode.ACTION_TYPE_UNKNOWN.value,
        )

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
