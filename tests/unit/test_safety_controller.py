from __future__ import annotations

from datetime import datetime, timezone
import unittest

from fc_auto.automation.hotkey_listener import HotkeyListener
from fc_auto.automation.safety_controller import SafetyController, SafetySnapshot, SafetyState
from fc_auto.domain.enums import StopReason
from fc_auto.domain.errors import SafetyControllerError


def fixed_now() -> datetime:
    return datetime(2026, 7, 8, 14, 30, 0, tzinfo=timezone.utc)


class SafetyControllerTests(unittest.TestCase):
    def test_initial_safe_state_is_ready(self) -> None:
        controller = SafetyController(clock=fixed_now)

        self.assertEqual(controller.state, SafetyState.READY)
        self.assertIsNone(controller.stop_reason)
        self.assertEqual(controller.retry_count, 0)

    def test_can_execute_action_false_in_stopped_state(self) -> None:
        controller = SafetyController(clock=fixed_now)
        controller.stop()

        self.assertFalse(controller.can_execute_action())

    def test_can_execute_action_false_in_paused_state(self) -> None:
        controller = SafetyController(clock=fixed_now)
        controller.pause()

        self.assertFalse(controller.can_execute_action())

    def test_can_execute_action_false_in_emergency_stopped_state(self) -> None:
        controller = SafetyController(clock=fixed_now)
        controller.emergency_stop()

        self.assertFalse(controller.can_execute_action())

    def test_can_execute_action_true_in_ready_state(self) -> None:
        controller = SafetyController(clock=fixed_now)

        self.assertTrue(controller.can_execute_action())

    def test_can_execute_action_true_in_running_state(self) -> None:
        controller = SafetyController(clock=fixed_now)
        controller.mark_running()

        self.assertTrue(controller.can_execute_action())

    def test_emergency_stop_changes_state_and_stop_reason(self) -> None:
        controller = SafetyController(clock=fixed_now)

        snapshot = controller.emergency_stop()

        self.assertEqual(controller.state, SafetyState.EMERGENCY_STOPPED)
        self.assertEqual(controller.stop_reason, StopReason.EMERGENCY_STOP)
        self.assertEqual(snapshot.state, SafetyState.EMERGENCY_STOPPED)

    def test_pause_changes_state(self) -> None:
        controller = SafetyController(clock=fixed_now)

        snapshot = controller.pause()

        self.assertEqual(snapshot.state, SafetyState.PAUSED)
        self.assertFalse(snapshot.can_execute)

    def test_resume_changes_state(self) -> None:
        controller = SafetyController(clock=fixed_now)
        controller.pause()

        snapshot = controller.resume()

        self.assertEqual(snapshot.state, SafetyState.RUNNING)
        self.assertTrue(snapshot.can_execute)

    def test_stop_changes_state_and_preserves_reason(self) -> None:
        controller = SafetyController(clock=fixed_now)

        snapshot = controller.stop(reason=StopReason.USER_STOP)

        self.assertEqual(snapshot.state, SafetyState.STOPPED)
        self.assertEqual(snapshot.stop_reason, StopReason.USER_STOP)

    def test_reset_clears_emergency_state(self) -> None:
        controller = SafetyController(clock=fixed_now)
        controller.emergency_stop()

        snapshot = controller.reset()

        self.assertEqual(snapshot.state, SafetyState.READY)
        self.assertIsNone(snapshot.stop_reason)
        self.assertTrue(snapshot.can_execute)

    def test_invalid_transition_raises_safety_controller_error(self) -> None:
        controller = SafetyController(clock=fixed_now)

        with self.assertRaisesRegex(SafetyControllerError, "Cannot resume"):
            controller.resume()

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        controller = SafetyController(clock=fixed_now, metadata=metadata)

        metadata["source"] = "changed"
        metadata["nested"]["value"] = 99
        snapshot = controller.pause(metadata={"action": "pause"})
        snapshot.metadata["nested"]["value"] = 2

        self.assertEqual(controller.metadata["source"], "caller")
        self.assertEqual(controller.metadata["nested"]["value"], 1)
        self.assertEqual(controller.metadata["action"], "pause")
        self.assertEqual(metadata["nested"]["value"], 99)

    def test_last_error_is_preserved(self) -> None:
        controller = SafetyController(clock=fixed_now)

        snapshot = controller.fail(RuntimeError("boom"))

        self.assertEqual(controller.state, SafetyState.FAILED)
        self.assertEqual(snapshot.last_error, "boom")
        self.assertEqual(snapshot.stop_reason, StopReason.CRITICAL_ERROR)

    def test_retry_counter_tracks_attempts(self) -> None:
        controller = SafetyController(max_retry=2, clock=fixed_now)

        snapshot = controller.record_retry()

        self.assertEqual(snapshot.retry_count, 1)
        self.assertFalse(controller.has_retry_exceeded())
        self.assertTrue(controller.can_execute_action())

    def test_retry_exceeding_max_retry_stops_controller(self) -> None:
        controller = SafetyController(max_retry=2, clock=fixed_now)

        controller.record_retry()
        controller.record_retry()
        snapshot = controller.record_retry()

        self.assertEqual(snapshot.state, SafetyState.STOPPED)
        self.assertEqual(snapshot.stop_reason, StopReason.MAX_RETRY_EXCEEDED)
        self.assertFalse(snapshot.can_execute)

    def test_hotkey_callback_triggers_emergency_stop(self) -> None:
        controller = SafetyController(clock=fixed_now)
        listener = HotkeyListener(clock=fixed_now)

        controller.attach_hotkeys(listener, emergency_stop_hotkey="ctrl+shift+q")
        listener.simulate_hotkey("emergency_stop")

        self.assertEqual(controller.state, SafetyState.EMERGENCY_STOPPED)
        self.assertEqual(controller.stop_reason, StopReason.EMERGENCY_STOP)

    def test_snapshot_serializes_to_dict(self) -> None:
        controller = SafetyController(clock=fixed_now, metadata={"source": "unit"})

        data = controller.snapshot().to_dict()

        self.assertEqual(data["state"], "READY")
        self.assertTrue(data["can_execute"])
        self.assertEqual(data["timestamp"], fixed_now().isoformat())
        self.assertEqual(data["metadata"], {"source": "unit"})

    def test_invalid_max_retry_is_rejected(self) -> None:
        with self.assertRaisesRegex(SafetyControllerError, "max_retry"):
            SafetyController(max_retry=0, clock=fixed_now)


if __name__ == "__main__":
    unittest.main()
