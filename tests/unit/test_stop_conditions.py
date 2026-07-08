from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import unittest

from fc_auto.domain.enums import StopReason
from fc_auto.workflow.stop_conditions import (
    StopConditionEvaluator,
    StopConditionResult,
    evaluate_stop_conditions,
)


@dataclass
class ContextLike:
    success: bool = False
    reset_window_ended: bool = False
    user_stop_requested: bool = False
    emergency_stop_requested: bool = False
    retry_count: int = 0
    max_retry: int | None = None
    ocr_failure_count: int = 0
    max_ocr_failures: int | None = None
    unknown_ui_state: bool = False
    critical_error: bool = False
    timeout: bool = False


class StopConditionTests(unittest.TestCase):
    def test_no_stop_condition_returns_false(self) -> None:
        result = evaluate_stop_conditions({})

        self.assertFalse(result.should_stop)
        self.assertIsNone(result.reason)

    def test_success_returns_stop_reason_success(self) -> None:
        result = evaluate_stop_conditions({"success": True})

        self.assertTrue(result.should_stop)
        self.assertEqual(result.reason, StopReason.SUCCESS)

    def test_reset_window_ended_returns_stop(self) -> None:
        result = evaluate_stop_conditions({"reset_window_ended": True})

        self.assertEqual(result.reason, StopReason.RESET_WINDOW_ENDED)

    def test_reset_window_end_time_returns_stop(self) -> None:
        now = datetime(2026, 7, 8, 16, 0, tzinfo=timezone.utc)
        result = evaluate_stop_conditions(
            {"active_window_end": now - timedelta(seconds=1)},
            clock=lambda: now,
        )

        self.assertEqual(result.reason, StopReason.RESET_WINDOW_ENDED)

    def test_user_stop_returns_stop(self) -> None:
        result = evaluate_stop_conditions({"user_stop_requested": True})

        self.assertEqual(result.reason, StopReason.USER_STOP)

    def test_emergency_stop_returns_stop(self) -> None:
        result = evaluate_stop_conditions({"emergency_stop_requested": True})

        self.assertEqual(result.reason, StopReason.EMERGENCY_STOP)

    def test_max_retry_reached_returns_stop(self) -> None:
        result = evaluate_stop_conditions({"retry_count": 3, "max_retry": 3})

        self.assertEqual(result.reason, StopReason.MAX_RETRY_EXCEEDED)

    def test_ocr_failure_flag_returns_stop(self) -> None:
        result = evaluate_stop_conditions({"ocr_failure": True})

        self.assertEqual(result.reason, StopReason.OCR_FAILURE)

    def test_ocr_failure_count_returns_stop(self) -> None:
        result = evaluate_stop_conditions({"ocr_failure_count": 2, "max_ocr_failures": 2})

        self.assertEqual(result.reason, StopReason.OCR_FAILURE)

    def test_unknown_ui_state_returns_stop(self) -> None:
        result = evaluate_stop_conditions({"unknown_ui_state": True})

        self.assertEqual(result.reason, StopReason.UI_STATE_UNKNOWN)

    def test_critical_error_returns_stop(self) -> None:
        result = evaluate_stop_conditions({"critical_error": True})

        self.assertEqual(result.reason, StopReason.CRITICAL_ERROR)

    def test_timeout_returns_stop(self) -> None:
        result = evaluate_stop_conditions({"timeout": True})

        self.assertEqual(result.reason, StopReason.TIMEOUT)

    def test_timeout_deadline_returns_stop(self) -> None:
        now = datetime(2026, 7, 8, 16, 0, tzinfo=timezone.utc)
        result = evaluate_stop_conditions({"timeout_at": now}, clock=lambda: now)

        self.assertEqual(result.reason, StopReason.TIMEOUT)

    def test_priority_behavior_when_multiple_conditions_are_true(self) -> None:
        result = evaluate_stop_conditions(
            {
                "success": True,
                "user_stop_requested": True,
                "emergency_stop_requested": True,
            }
        )

        self.assertEqual(result.reason, StopReason.EMERGENCY_STOP)

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}

        result = evaluate_stop_conditions({"success": True}, metadata=metadata)
        metadata["source"] = "changed"
        metadata["nested"]["value"] = 99
        result.metadata["nested"]["value"] = 2

        self.assertEqual(result.metadata["source"], "caller")
        self.assertEqual(metadata["nested"]["value"], 99)

    def test_serialization_to_dict(self) -> None:
        result = StopConditionResult.stop(
            StopReason.USER_STOP,
            message="user clicked stop",
            metadata={"source": "unit"},
        )

        self.assertEqual(
            result.to_dict(),
            {
                "should_stop": True,
                "reason": "USER_STOP",
                "message": "user clicked stop",
                "metadata": {"source": "unit"},
            },
        )

    def test_evaluator_works_with_context_like_object(self) -> None:
        context = ContextLike(retry_count=5, max_retry=5)

        result = StopConditionEvaluator().evaluate(context)

        self.assertEqual(result.reason, StopReason.MAX_RETRY_EXCEEDED)

    def test_evaluator_works_with_dictionary_input(self) -> None:
        result = StopConditionEvaluator().evaluate({"ui_state_unknown": True})

        self.assertEqual(result.reason, StopReason.UI_STATE_UNKNOWN)


if __name__ == "__main__":
    unittest.main()
