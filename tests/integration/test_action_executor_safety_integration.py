from pathlib import Path
import unittest

from fc_auto.automation.action_executor import ActionExecutor, ActionResult
from fc_auto.automation.keyboard_controller import KeyboardController
from fc_auto.automation.mouse_controller import MouseController
from fc_auto.automation.safety_controller import SafetyController
from fc_auto.domain.errors import ActionExecutorError
from fc_auto.safety.click_permission import ClickPermission
from fc_auto.safety.focus_guard import FocusGuard
from fc_auto.safety.region_guard import RegionGuard
from fc_auto.safety.safety_policy import SafetyDecisionCode, SafetyPolicy


ROOT = Path(__file__).resolve().parents[2]


class FakeFocusProvider:
    def __init__(self, focused: bool = True) -> None:
        self.focused = focused

    def is_focused(self, expected_target: str | None = None) -> bool:
        return self.focused


class ActionExecutorSafetyIntegrationTests(unittest.TestCase):
    def make_executor(self, *, focused: bool = True) -> ActionExecutor:
        click_permission = ClickPermission(
            safety_policy=SafetyPolicy(allowed_action_types=("click",)),
            focus_guard=FocusGuard(
                expected_target="FC Online",
                provider=FakeFocusProvider(focused),
            ),
            region_guard=RegionGuard(
                {"buy_button": {"x": 10, "y": 20, "width": 100, "height": 50}}
            ),
        )
        return ActionExecutor(
            mouse_controller=MouseController(),
            keyboard_controller=KeyboardController(),
            safety_controller=SafetyController(),
            click_permission=click_permission,
            safety_policy=SafetyPolicy(allowed_action_types=("press",)),
            require_safety_decisions=True,
        )

    def test_integrated_safety_stack_allows_dry_run_click(self) -> None:
        executor = self.make_executor()

        result = executor.click(
            50,
            40,
            region_id="buy_button",
            workflow_state="RUNNING",
        )

        self.assertTrue(result.success)
        self.assertFalse(result.blocked)
        self.assertTrue(result.dry_run)
        self.assertEqual(executor.mouse_controller.actions[0].action, "click")
        self.assertEqual(
            result.metadata["safety_decisions"][-1]["reason_code"],
            SafetyDecisionCode.ALLOWED.value,
        )

    def test_integrated_safety_stack_blocks_unfocused_click_before_backend(self) -> None:
        executor = self.make_executor(focused=False)

        with self.assertRaises(ActionExecutorError) as context:
            executor.click(
                50,
                40,
                region_id="buy_button",
                workflow_state="RUNNING",
            )

        self.assertEqual(executor.mouse_controller.actions, ())
        action_result = context.exception.action_result
        self.assertIsInstance(action_result, ActionResult)
        assert isinstance(action_result, ActionResult)
        self.assertTrue(action_result.blocked)
        self.assertEqual(
            action_result.metadata["safety_decisions"][-1]["reason_code"],
            SafetyDecisionCode.FOCUS_NOT_CONFIRMED.value,
        )

    def test_integrated_policy_blocks_keyboard_action_before_backend(self) -> None:
        executor = self.make_executor()

        with self.assertRaises(ActionExecutorError) as context:
            executor.type_text("140000")

        self.assertEqual(executor.keyboard_controller.actions, ())
        action_result = context.exception.action_result
        self.assertIsInstance(action_result, ActionResult)
        assert isinstance(action_result, ActionResult)
        self.assertEqual(
            action_result.metadata["safety_decisions"][-1]["reason_code"],
            SafetyDecisionCode.ACTION_TYPE_UNKNOWN.value,
        )

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = (ROOT / "src" / "fc_auto" / "automation" / "action_executor.py").read_text(
            encoding="utf-8"
        )
        forbidden_terms = [
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "cv2",
            "ReadProcessMemory",
            "CreateRemoteThread",
        ]

        for term in forbidden_terms:
            self.assertNotIn(term, source)


if __name__ == "__main__":
    unittest.main()
