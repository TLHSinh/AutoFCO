import unittest

from fc_auto.safety.click_permission import ClickActionRequest, ClickPermission
from fc_auto.safety.focus_guard import FocusGuard
from fc_auto.safety.region_guard import RegionGuard
from fc_auto.safety.safety_policy import SafetyDecisionCode, SafetyPolicy


class FakeFocusProvider:
    def __init__(self, focused: bool) -> None:
        self.focused = focused

    def is_focused(self, expected_target: str | None = None) -> bool:
        return self.focused


class ClickPermissionTests(unittest.TestCase):
    def make_permission(self, *, focused: bool = True) -> ClickPermission:
        return ClickPermission(
            safety_policy=SafetyPolicy(),
            focus_guard=FocusGuard(provider=FakeFocusProvider(focused)),
            region_guard=RegionGuard(
                {"buy_button": {"x": 10, "y": 20, "width": 100, "height": 50}}
            ),
        )

    def make_request(self, **overrides: object) -> ClickActionRequest:
        data = {
            "action_type": "click",
            "region_id": "buy_button",
            "x": 50,
            "y": 40,
            "workflow_state": "RUNNING",
            "safety_state": "RUNNING",
            "metadata": {"source": "test"},
        }
        data.update(overrides)
        return ClickActionRequest(**data)

    def test_allows_valid_safe_mock_click(self) -> None:
        decision = self.make_permission().evaluate(self.make_request())

        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.ALLOWED.value)

    def test_blocks_emergency_stop(self) -> None:
        decision = self.make_permission().evaluate(
            self.make_request(safety_state="EMERGENCY_STOPPED")
        )

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.SAFETY_STATE_BLOCKED.value)

    def test_blocks_unfocused_target(self) -> None:
        decision = self.make_permission(focused=False).evaluate(self.make_request())

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.FOCUS_NOT_CONFIRMED.value)

    def test_blocks_point_outside_allowed_region(self) -> None:
        decision = self.make_permission().evaluate(self.make_request(x=500))

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.POINT_OUTSIDE_REGION.value)

    def test_blocks_unknown_action_type(self) -> None:
        decision = self.make_permission().evaluate(self.make_request(action_type="drag"))

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.ACTION_TYPE_UNKNOWN.value)

    def test_blocks_missing_region_or_action_data(self) -> None:
        missing_region = self.make_permission().evaluate(self.make_request(region_id=None))
        missing_action = self.make_permission().evaluate(self.make_request(action_type=None))

        self.assertFalse(missing_region.allowed)
        self.assertFalse(missing_action.allowed)
        self.assertEqual(missing_region.reason_code, SafetyDecisionCode.INPUT_INCOMPLETE.value)
        self.assertEqual(missing_action.reason_code, SafetyDecisionCode.INPUT_INCOMPLETE.value)

    def test_blocks_workflow_state_that_is_not_running(self) -> None:
        decision = self.make_permission().evaluate(self.make_request(workflow_state="IDLE"))

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.WORKFLOW_STATE_BLOCKED.value)

    def test_allows_only_explicit_sell_click_states(self) -> None:
        for state in (
            "OPENING_INITIAL_SELL_WINDOW",
            "OPENING_SELL_WINDOW",
            "CLOSING_SELL_WINDOW",
            "SELECTING_NEW_MIN_PRICE",
            "SUBMITTING_SELL_ONCE",
            "REOPENING_SELL_FOR_VERIFICATION",
        ):
            with self.subTest(state=state):
                self.assertTrue(
                    self.make_permission().evaluate(self.make_request(workflow_state=state)).allowed
                )
        self.assertFalse(
            self.make_permission()
            .evaluate(self.make_request(workflow_state="WAITING_FOR_SELL_WINDOW"))
            .allowed
        )

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"nested": {"value": 1}}
        request = self.make_request(metadata=metadata)

        decision = self.make_permission().evaluate(request)
        metadata["nested"]["value"] = 2

        self.assertEqual(decision.metadata["metadata"]["nested"]["value"], 1)


if __name__ == "__main__":
    unittest.main()
