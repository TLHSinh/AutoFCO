from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from fc_auto.domain.enums import ActionType, WorkflowState
from fc_auto.domain.errors import WorkflowStateMachineError
from fc_auto.workflow.state_machine import StateTransition, WorkflowStateMachine
from fc_auto.workflow.workflow_context import WorkflowContext


class IncrementingClock:
    def __init__(self) -> None:
        self.current = datetime(2026, 7, 8, 16, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        value = self.current
        self.current += timedelta(seconds=1)
        return value


class WorkflowStateMachineTests(unittest.TestCase):
    def test_initial_state(self) -> None:
        machine = WorkflowStateMachine()

        self.assertEqual(machine.current_state, WorkflowState.IDLE)
        self.assertFalse(machine.is_terminal())
        self.assertEqual(machine.history, [])

    def test_valid_transition_changes_state(self) -> None:
        machine = WorkflowStateMachine()

        transition = machine.transition_to(WorkflowState.WAITING_FOR_RESET_WINDOW)

        self.assertEqual(machine.current_state, WorkflowState.WAITING_FOR_RESET_WINDOW)
        self.assertEqual(transition.from_state, WorkflowState.IDLE)
        self.assertEqual(transition.to_state, WorkflowState.WAITING_FOR_RESET_WINDOW)

    def test_invalid_transition_is_rejected(self) -> None:
        machine = WorkflowStateMachine()

        with self.assertRaisesRegex(WorkflowStateMachineError, "Cannot transition"):
            machine.transition_to(WorkflowState.SUBMIT_ORDER)

    def test_transition_history_is_recorded(self) -> None:
        machine = WorkflowStateMachine()

        machine.transition_to(WorkflowState.WAITING_FOR_RESET_WINDOW)
        machine.transition_to(WorkflowState.PREPARE_TARGET_PLAYER)

        self.assertEqual(len(machine.history), 2)
        self.assertEqual(machine.history[1].to_state, WorkflowState.PREPARE_TARGET_PLAYER)

    def test_reason_is_preserved(self) -> None:
        machine = WorkflowStateMachine()

        transition = machine.transition_to(
            WorkflowState.WAITING_FOR_RESET_WINDOW,
            reason="entered reset wait",
        )

        self.assertEqual(transition.reason, "entered reset wait")

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        machine = WorkflowStateMachine()

        transition = machine.transition_to(
            WorkflowState.WAITING_FOR_RESET_WINDOW,
            metadata=metadata,
        )
        metadata["source"] = "changed"
        metadata["nested"]["value"] = 99
        transition.metadata["nested"]["value"] = 2

        self.assertEqual(transition.metadata["source"], "caller")
        self.assertEqual(metadata["nested"]["value"], 99)

    def test_terminal_state_cannot_transition_to_active_state(self) -> None:
        machine = WorkflowStateMachine()

        machine.transition_to(WorkflowState.STOPPED)

        self.assertTrue(machine.is_terminal())
        with self.assertRaisesRegex(WorkflowStateMachineError, "Cannot transition"):
            machine.transition_to(WorkflowState.WAITING_FOR_RESET_WINDOW)

    def test_can_transition_to_behavior(self) -> None:
        machine = WorkflowStateMachine()

        self.assertTrue(machine.can_transition_to(WorkflowState.WAITING_FOR_RESET_WINDOW))
        self.assertFalse(machine.can_transition_to(WorkflowState.SUBMIT_ORDER))

    def test_is_terminal_behavior(self) -> None:
        machine = WorkflowStateMachine()

        self.assertFalse(machine.is_terminal(WorkflowState.MONITOR_PRICE))
        self.assertTrue(machine.is_terminal(WorkflowState.SUCCESS))

    def test_serialization_to_dict(self) -> None:
        machine = WorkflowStateMachine(clock=IncrementingClock())

        machine.transition_to(WorkflowState.WAITING_FOR_RESET_WINDOW, reason="start")
        data = machine.to_dict()

        self.assertEqual(data["initial_state"], "IDLE")
        self.assertEqual(data["current_state"], "WAITING_FOR_RESET_WINDOW")
        self.assertFalse(data["is_terminal"])
        self.assertEqual(data["history"][0]["reason"], "start")

    def test_workflow_context_state_is_updated(self) -> None:
        context = WorkflowContext(action_type=ActionType.BUY, player_row=1)
        machine = WorkflowStateMachine(context=context)

        machine.transition_to(WorkflowState.WAITING_FOR_RESET_WINDOW)

        self.assertEqual(context.state, WorkflowState.WAITING_FOR_RESET_WINDOW)

    def test_reset_from_terminal_state_returns_to_initial_state(self) -> None:
        machine = WorkflowStateMachine(clock=IncrementingClock())

        machine.transition_to(WorkflowState.FAILED, reason="error")
        transition = machine.reset(metadata={"source": "unit"})

        self.assertEqual(machine.current_state, WorkflowState.IDLE)
        self.assertIsInstance(transition, StateTransition)
        self.assertEqual(transition.from_state, WorkflowState.FAILED)
        self.assertEqual(transition.to_state, WorkflowState.IDLE)
        self.assertEqual(transition.metadata, {"source": "unit"})


if __name__ == "__main__":
    unittest.main()
