from __future__ import annotations

from datetime import datetime, timezone
import importlib
import sys
import unittest

from fc_auto.automation.hotkey_listener import HotkeyListener, HotkeyRegistration
from fc_auto.domain.errors import HotkeyListenerError


def fixed_now() -> datetime:
    return datetime(2026, 7, 8, 14, 0, 0, tzinfo=timezone.utc)


class FakeHotkeyBackend:
    def __init__(
        self,
        *,
        register_error: Exception | None = None,
        start_error: Exception | None = None,
        stop_error: Exception | None = None,
    ) -> None:
        self.register_error = register_error
        self.start_error = start_error
        self.stop_error = stop_error
        self.registered: list[tuple[str, str]] = []
        self.started = False
        self.stopped = False

    def register_hotkey(self, hotkey: str, callback: object, action: str) -> None:
        if self.register_error is not None:
            raise self.register_error
        self.registered.append((hotkey, action))

    def start(self) -> None:
        if self.start_error is not None:
            raise self.start_error
        self.started = True

    def stop(self) -> None:
        if self.stop_error is not None:
            raise self.stop_error
        self.stopped = True


class HotkeyListenerTests(unittest.TestCase):
    def test_create_hotkey_listener_without_real_dependencies(self) -> None:
        listener = HotkeyListener(clock=fixed_now)

        self.assertTrue(listener.dry_run)
        self.assertFalse(listener.is_started)
        self.assertEqual(listener.registrations, ())

    def test_dry_run_registration_records_intended_hotkey(self) -> None:
        listener = HotkeyListener(clock=fixed_now)

        registration = listener.register_hotkey(
            "emergency_stop",
            " Ctrl + Shift + Q ",
            lambda: None,
            metadata={"source": "unit"},
        )

        self.assertIsInstance(registration, HotkeyRegistration)
        self.assertEqual(registration.action, "emergency_stop")
        self.assertEqual(registration.hotkey, "ctrl+shift+q")
        self.assertTrue(registration.dry_run)
        self.assertEqual(len(listener.registrations), 1)

    def test_dry_run_registration_does_not_call_backend(self) -> None:
        backend = FakeHotkeyBackend()
        listener = HotkeyListener(backend=backend, dry_run=True, clock=fixed_now)

        listener.register_hotkey("emergency_stop", "ctrl+shift+q", lambda: None)

        self.assertEqual(backend.registered, [])

    def test_fake_backend_register_is_called_when_dry_run_false(self) -> None:
        backend = FakeHotkeyBackend()
        listener = HotkeyListener(backend=backend, dry_run=False, clock=fixed_now)

        registration = listener.register_hotkey("emergency_stop", "ctrl+shift+q", lambda: None)

        self.assertEqual(backend.registered, [("ctrl+shift+q", "emergency_stop")])
        self.assertFalse(registration.dry_run)

    def test_start_calls_fake_backend_when_dry_run_false(self) -> None:
        backend = FakeHotkeyBackend()
        listener = HotkeyListener(backend=backend, dry_run=False, clock=fixed_now)

        listener.start()

        self.assertTrue(backend.started)
        self.assertTrue(listener.is_started)

    def test_stop_calls_fake_backend_when_dry_run_false(self) -> None:
        backend = FakeHotkeyBackend()
        listener = HotkeyListener(backend=backend, dry_run=False, clock=fixed_now)

        listener.start()
        listener.stop()

        self.assertTrue(backend.stopped)
        self.assertFalse(listener.is_started)

    def test_simulated_callback_execution_works(self) -> None:
        calls: list[str] = []
        listener = HotkeyListener(clock=fixed_now)
        listener.register_hotkey("emergency_stop", "ctrl+shift+q", lambda: calls.append("stop"))

        listener.simulate_hotkey("emergency_stop")

        self.assertEqual(calls, ["stop"])

    def test_empty_hotkey_is_rejected(self) -> None:
        listener = HotkeyListener(clock=fixed_now)

        with self.assertRaisesRegex(HotkeyListenerError, "Hotkey value"):
            listener.register_hotkey("emergency_stop", " ", lambda: None)

    def test_missing_callback_is_rejected(self) -> None:
        listener = HotkeyListener(clock=fixed_now)

        with self.assertRaisesRegex(HotkeyListenerError, "callback"):
            listener.register_hotkey("emergency_stop", "ctrl+shift+q", None)  # type: ignore[arg-type]

    def test_backend_register_failure_raises_hotkey_listener_error(self) -> None:
        listener = HotkeyListener(
            backend=FakeHotkeyBackend(register_error=RuntimeError("backend down")),
            dry_run=False,
            clock=fixed_now,
        )

        with self.assertRaisesRegex(HotkeyListenerError, "registration failed"):
            listener.register_hotkey("emergency_stop", "ctrl+shift+q", lambda: None)

    def test_backend_start_failure_raises_hotkey_listener_error(self) -> None:
        listener = HotkeyListener(
            backend=FakeHotkeyBackend(start_error=RuntimeError("backend down")),
            dry_run=False,
            clock=fixed_now,
        )

        with self.assertRaisesRegex(HotkeyListenerError, "start failed"):
            listener.start()

    def test_backend_stop_failure_raises_hotkey_listener_error(self) -> None:
        listener = HotkeyListener(
            backend=FakeHotkeyBackend(stop_error=RuntimeError("backend down")),
            dry_run=False,
            clock=fixed_now,
        )

        with self.assertRaisesRegex(HotkeyListenerError, "stop failed"):
            listener.stop()

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        listener = HotkeyListener(clock=fixed_now)

        registration = listener.register_hotkey(
            "emergency_stop",
            "ctrl+shift+q",
            lambda: None,
            metadata=metadata,
        )

        metadata["source"] = "changed"
        metadata["nested"]["value"] = 99
        registration.metadata["nested"]["value"] = 2

        self.assertEqual(registration.metadata["source"], "caller")
        self.assertEqual(metadata["nested"]["value"], 99)

    def test_module_import_does_not_require_pynput_or_keyboard(self) -> None:
        module = importlib.import_module("fc_auto.automation.hotkey_listener")

        self.assertIsNotNone(module.HotkeyListener)
        self.assertNotIn("pynput", sys.modules)
        self.assertNotIn("keyboard", sys.modules)

    def test_dry_run_false_without_backend_is_rejected(self) -> None:
        listener = HotkeyListener(dry_run=False, clock=fixed_now)

        with self.assertRaisesRegex(HotkeyListenerError, "injected backend"):
            listener.start()


if __name__ == "__main__":
    unittest.main()
