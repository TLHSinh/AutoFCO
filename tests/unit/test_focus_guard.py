import unittest

from fc_auto.safety.focus_guard import FocusGuard
from fc_auto.safety.safety_policy import SafetyDecisionCode


class FakeFocusProvider:
    def __init__(self, focused: bool) -> None:
        self.focused = focused

    def is_focused(self, expected_target: str | None = None) -> bool:
        return self.focused


class FailingFocusProvider:
    def is_focused(self, expected_target: str | None = None) -> bool:
        raise RuntimeError("provider failed")


class FocusGuardTests(unittest.TestCase):
    def test_default_fail_closed_behavior(self) -> None:
        result = FocusGuard(expected_target="FC Online").check_focus()

        self.assertFalse(result.focused)
        self.assertEqual(result.reason_code, SafetyDecisionCode.FOCUS_NOT_CONFIRMED.value)

    def test_fake_provider_focused_behavior(self) -> None:
        result = FocusGuard(provider=FakeFocusProvider(True)).check_focus()

        self.assertTrue(result.focused)
        self.assertEqual(result.reason_code, SafetyDecisionCode.ALLOWED.value)

    def test_fake_provider_unfocused_behavior(self) -> None:
        result = FocusGuard(provider=FakeFocusProvider(False)).check_focus()

        self.assertFalse(result.focused)
        self.assertEqual(result.reason_code, SafetyDecisionCode.FOCUS_NOT_CONFIRMED.value)

    def test_provider_error_fails_closed(self) -> None:
        result = FocusGuard(provider=FailingFocusProvider()).check_focus()

        self.assertFalse(result.focused)
        self.assertEqual(result.reason_code, SafetyDecisionCode.FOCUS_NOT_CONFIRMED.value)
        self.assertEqual(result.metadata["provider_error"], "provider failed")

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"nested": {"value": 1}}
        result = FocusGuard(metadata=metadata).check_focus()

        metadata["nested"]["value"] = 2

        self.assertEqual(result.metadata["nested"]["value"], 1)


if __name__ == "__main__":
    unittest.main()
