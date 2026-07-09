import unittest

from fc_auto.domain.errors import SafetyPolicyError
from fc_auto.safety.safety_policy import (
    SafetyDecisionCode,
    SafetyMode,
    SafetyPolicy,
)


class SafetyPolicyTests(unittest.TestCase):
    def test_default_deny_unknown_action_behavior(self) -> None:
        decision = SafetyPolicy().evaluate_action("unknown_action")

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.ACTION_TYPE_UNKNOWN.value)

    def test_mock_dry_run_allows_safe_action_type(self) -> None:
        decision = SafetyPolicy().evaluate_action("click", region_id="buy_button")

        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.ALLOWED.value)
        self.assertEqual(decision.action_type, "click")
        self.assertEqual(decision.region_id, "buy_button")

    def test_future_production_mode_remains_conservative(self) -> None:
        policy = SafetyPolicy(mode=SafetyMode.PRODUCTION)

        decision = policy.evaluate_action("click", region_id="buy_button")

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.PRODUCTION_MODE_DISABLED.value)

    def test_missing_action_type_is_blocked(self) -> None:
        decision = SafetyPolicy().evaluate_action("")

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.ACTION_TYPE_MISSING.value)

    def test_policy_serializes_to_dict(self) -> None:
        policy = SafetyPolicy(metadata={"source": "test"})

        self.assertEqual(
            policy.to_dict(),
            {
                "mode": "MOCK_DRY_RUN",
                "allowed_action_types": ["click"],
                "production_enabled": False,
                "metadata": {"source": "test"},
            },
        )

    def test_invalid_policy_mode_is_rejected(self) -> None:
        with self.assertRaises(SafetyPolicyError):
            SafetyPolicy(mode="REAL_NOW")

    def test_decision_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"nested": {"value": 1}}
        decision = SafetyPolicy().evaluate_action("click", metadata=metadata)

        metadata["nested"]["value"] = 2

        self.assertEqual(decision.metadata["nested"]["value"], 1)


if __name__ == "__main__":
    unittest.main()
