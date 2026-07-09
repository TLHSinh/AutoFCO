import unittest

from fc_auto.domain.errors import SafetyGuardError
from fc_auto.domain.value_objects import Region
from fc_auto.safety.region_guard import RegionGuard, SafeRegion
from fc_auto.safety.safety_policy import SafetyDecisionCode


class RegionGuardTests(unittest.TestCase):
    def test_valid_point_inside_region(self) -> None:
        guard = RegionGuard({"buy_button": {"x": 10, "y": 20, "width": 100, "height": 50}})

        decision = guard.check_point("buy_button", 50, 40, action_type="click")

        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.ALLOWED.value)

    def test_point_outside_region(self) -> None:
        guard = RegionGuard({"buy_button": {"x": 10, "y": 20, "width": 100, "height": 50}})

        decision = guard.check_point("buy_button", 200, 40, action_type="click")

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.POINT_OUTSIDE_REGION.value)

    def test_invalid_rectangle_is_rejected(self) -> None:
        with self.assertRaises(SafetyGuardError):
            SafeRegion(region_id="bad", x=0, y=0, width=0, height=10)

    def test_unknown_region_is_blocked(self) -> None:
        guard = RegionGuard({"buy_button": {"x": 10, "y": 20, "width": 100, "height": 50}})

        decision = guard.check_point("missing", 50, 40, action_type="click")

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.REGION_MISSING.value)

    def test_domain_region_can_be_used(self) -> None:
        guard = RegionGuard([Region(name="sell_button", x=0, y=0, width=20, height=20)])

        self.assertTrue(guard.check_point("sell_button", 19, 19).allowed)

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"nested": {"value": 1}}
        guard = RegionGuard({"buy_button": SafeRegion("buy_button", 0, 0, 10, 10)})

        decision = guard.check_point("buy_button", 1, 1, metadata=metadata)
        metadata["nested"]["value"] = 2

        self.assertEqual(decision.metadata["nested"]["value"], 1)


if __name__ == "__main__":
    unittest.main()
