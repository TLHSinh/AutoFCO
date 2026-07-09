import unittest
from pathlib import Path

from fc_auto.safety.click_permission import ClickActionRequest, ClickPermission
from fc_auto.safety.focus_guard import FocusGuard
from fc_auto.safety.region_guard import RegionGuard
from fc_auto.safety.safety_policy import SafetyDecisionCode, SafetyPolicy


ROOT = Path(__file__).resolve().parents[2]


class FakeFocusProvider:
    def __init__(self, focused: bool) -> None:
        self.focused = focused

    def is_focused(self, expected_target: str | None = None) -> bool:
        return self.focused


class ProductionSafetyGuardsIntegrationTests(unittest.TestCase):
    def make_permission(self, *, focused: bool = True) -> ClickPermission:
        return ClickPermission(
            safety_policy=SafetyPolicy(),
            focus_guard=FocusGuard(
                expected_target="FC Online",
                provider=FakeFocusProvider(focused),
            ),
            region_guard=RegionGuard(
                {
                    "buy_button": {
                        "x": 100,
                        "y": 200,
                        "width": 80,
                        "height": 30,
                    }
                }
            ),
        )

    def test_safety_stack_allows_safe_mock_click(self) -> None:
        request = ClickActionRequest(
            action_type="click",
            region_id="buy_button",
            x=120,
            y=220,
            workflow_state="RUNNING",
            safety_state="RUNNING",
        )

        decision = self.make_permission().evaluate(request)

        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.ALLOWED.value)

    def test_safety_stack_fails_closed_when_focus_is_missing(self) -> None:
        request = ClickActionRequest(
            action_type="click",
            region_id="buy_button",
            x=120,
            y=220,
            workflow_state="RUNNING",
            safety_state="RUNNING",
        )

        decision = self.make_permission(focused=False).evaluate(request)

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.FOCUS_NOT_CONFIRMED.value)

    def test_safety_stack_blocks_out_of_region_click(self) -> None:
        request = ClickActionRequest(
            action_type="click",
            region_id="buy_button",
            x=10,
            y=20,
            workflow_state="RUNNING",
            safety_state="RUNNING",
        )

        decision = self.make_permission().evaluate(request)

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.POINT_OUTSIDE_REGION.value)

    def test_safety_stack_blocks_emergency_stop_state(self) -> None:
        request = ClickActionRequest(
            action_type="click",
            region_id="buy_button",
            x=120,
            y=220,
            workflow_state="RUNNING",
            safety_state="EMERGENCY_STOPPED",
        )

        decision = self.make_permission().evaluate(request)

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.SAFETY_STATE_BLOCKED.value)

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        safety_files = [
            ROOT / "src" / "fc_auto" / "safety" / "focus_guard.py",
            ROOT / "src" / "fc_auto" / "safety" / "region_guard.py",
            ROOT / "src" / "fc_auto" / "safety" / "click_permission.py",
            ROOT / "src" / "fc_auto" / "safety" / "safety_policy.py",
        ]
        forbidden_terms = [
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "cv2",
            "win32gui",
            "ReadProcessMemory",
            "CreateRemoteThread",
        ]

        for path in safety_files:
            source = path.read_text(encoding="utf-8")
            for term in forbidden_terms:
                self.assertNotIn(term, source)


if __name__ == "__main__":
    unittest.main()
