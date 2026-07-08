from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from fc_auto.domain.enums import ActionType, SpeedMode, StopReason, WorkflowState
from fc_auto.domain.errors import WorkflowContextError
from fc_auto.workflow.workflow_context import WorkflowContext


class IncrementingClock:
    def __init__(self) -> None:
        self.current = datetime(2026, 7, 8, 15, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        value = self.current
        self.current += timedelta(seconds=1)
        return value


class WorkflowContextTests(unittest.TestCase):
    def test_creating_buy_workflow_context(self) -> None:
        context = WorkflowContext(action_type=ActionType.BUY, player_row=2)

        self.assertEqual(context.action_type, ActionType.BUY)
        self.assertEqual(context.player_row, 2)
        self.assertEqual(context.state, WorkflowState.IDLE)

    def test_creating_sell_workflow_context(self) -> None:
        context = WorkflowContext(action_type="SELL", player_row=1)

        self.assertEqual(context.action_type, ActionType.SELL)

    def test_invalid_player_row_is_rejected(self) -> None:
        with self.assertRaisesRegex(WorkflowContextError, "player_row"):
            WorkflowContext(action_type=ActionType.BUY, player_row=0)

    def test_retry_count_default_is_zero(self) -> None:
        context = WorkflowContext(action_type=ActionType.BUY, player_row=1)

        self.assertEqual(context.retry_count, 0)

    def test_increment_retry_works(self) -> None:
        context = WorkflowContext(action_type=ActionType.BUY, player_row=1)

        retry_count = context.increment_retry()

        self.assertEqual(retry_count, 1)
        self.assertEqual(context.retry_count, 1)

    def test_max_retry_check_works(self) -> None:
        context = WorkflowContext(action_type=ActionType.BUY, player_row=1, max_retry=1)

        context.increment_retry()
        self.assertFalse(context.has_retry_exceeded())
        context.increment_retry()
        self.assertTrue(context.has_retry_exceeded())

    def test_update_price_stores_last_and_current_price(self) -> None:
        context = WorkflowContext(action_type=ActionType.BUY, player_row=1)

        context.update_price(last_price=140000, current_price=150000, target_price=150000)

        self.assertEqual(context.last_price, 140000)
        self.assertEqual(context.current_price, 150000)
        self.assertEqual(context.target_price, 150000)

    def test_update_price_uses_previous_current_as_last_price(self) -> None:
        context = WorkflowContext(action_type=ActionType.SELL, player_row=1)

        context.update_price(current_price=114000)
        context.update_price(current_price=110000)

        self.assertEqual(context.last_price, 114000)
        self.assertEqual(context.current_price, 110000)

    def test_mark_success_sets_success_and_ended_at(self) -> None:
        clock = IncrementingClock()
        context = WorkflowContext(action_type=ActionType.BUY, player_row=1, clock=clock)

        context.mark_success()

        self.assertTrue(context.success)
        self.assertEqual(context.state, WorkflowState.SUCCESS)
        self.assertEqual(context.stop_reason, StopReason.BUY_SUCCESS)
        self.assertIsNotNone(context.ended_at)

    def test_mark_stopped_preserves_stop_reason(self) -> None:
        context = WorkflowContext(action_type=ActionType.SELL, player_row=1)

        context.mark_stopped(StopReason.USER_STOP)

        self.assertFalse(context.success)
        self.assertEqual(context.state, WorkflowState.STOPPED)
        self.assertEqual(context.stop_reason, StopReason.USER_STOP)
        self.assertIsNotNone(context.ended_at)

    def test_mark_failed_preserves_last_error(self) -> None:
        context = WorkflowContext(action_type=ActionType.BUY, player_row=1)

        context.mark_failed(RuntimeError("ocr failed"), reason=StopReason.OCR_FAILURE)

        self.assertFalse(context.success)
        self.assertEqual(context.state, WorkflowState.FAILED)
        self.assertEqual(context.stop_reason, StopReason.OCR_FAILURE)
        self.assertEqual(context.last_error, "ocr failed")

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        context = WorkflowContext(action_type=ActionType.BUY, player_row=1, metadata=metadata)

        metadata["source"] = "changed"
        metadata["nested"]["value"] = 99
        context.increment_retry(metadata={"attempt": {"value": 1}})
        context.metadata["attempt"]["value"] = 2

        self.assertEqual(context.metadata["source"], "caller")
        self.assertEqual(context.metadata["nested"]["value"], 1)
        self.assertEqual(metadata["nested"]["value"], 99)

    def test_serialization_to_dict(self) -> None:
        started_at = datetime(2026, 7, 8, 15, 0, 0, tzinfo=timezone.utc)
        context = WorkflowContext(
            action_type=ActionType.BUY,
            player_row=2,
            workflow_run_id=10,
            profile_id=3,
            profile_name="Ronaldo",
            quantity=1,
            reset_start_expression="L-40",
            reset_end_expression="C-15",
            speed_mode=SpeedMode.NORMAL,
            started_at=started_at,
            metadata={"source": "unit"},
        )

        data = context.to_dict()

        self.assertEqual(data["action_type"], "BUY")
        self.assertEqual(data["player_row"], 2)
        self.assertEqual(data["workflow_run_id"], 10)
        self.assertEqual(data["speed_mode"], "NORMAL")
        self.assertEqual(data["started_at"], started_at.isoformat())
        self.assertEqual(data["metadata"], {"source": "unit"})

    def test_timestamps_are_set(self) -> None:
        clock = IncrementingClock()
        context = WorkflowContext(action_type=ActionType.SELL, player_row=1, clock=clock)

        self.assertIsNotNone(context.started_at)
        self.assertEqual(context.started_at, context.updated_at)
        context.increment_retry()
        self.assertGreater(context.updated_at, context.started_at)

    def test_invalid_mode_is_rejected(self) -> None:
        with self.assertRaisesRegex(WorkflowContextError, "action type"):
            WorkflowContext(action_type="TRADE", player_row=1)


if __name__ == "__main__":
    unittest.main()
