from __future__ import annotations

from datetime import datetime, timezone
import importlib
import sys
import unittest

from fc_auto.automation.mouse_controller import MouseActionResult, MouseController
from fc_auto.domain.errors import MouseControllerError


def fixed_now() -> datetime:
    return datetime(2026, 7, 8, 13, 5, 0, tzinfo=timezone.utc)


class FakeMouseBackend:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.moves: list[tuple[int, int]] = []
        self.clicks: list[tuple[int, int, str]] = []

    def move_to(self, x: int, y: int) -> None:
        if self.error is not None:
            raise self.error
        self.moves.append((x, y))

    def click(self, x: int, y: int, button: str) -> None:
        if self.error is not None:
            raise self.error
        self.clicks.append((x, y, button))


class MouseControllerTests(unittest.TestCase):
    def test_create_mouse_controller_in_dry_run_mode(self) -> None:
        controller = MouseController(clock=fixed_now)

        self.assertTrue(controller.dry_run)
        self.assertEqual(controller.actions, ())

    def test_dry_run_click_does_not_call_backend(self) -> None:
        backend = FakeMouseBackend()
        controller = MouseController(backend=backend, dry_run=True, clock=fixed_now)

        controller.click(10, 20)

        self.assertEqual(backend.clicks, [])

    def test_dry_run_move_to_does_not_call_backend(self) -> None:
        backend = FakeMouseBackend()
        controller = MouseController(backend=backend, dry_run=True, clock=fixed_now)

        controller.move_to(10, 20)

        self.assertEqual(backend.moves, [])

    def test_dry_run_records_intended_action(self) -> None:
        controller = MouseController(clock=fixed_now)

        result = controller.click(10, 20, button="left", metadata={"purpose": "unit"})

        self.assertIsInstance(result, MouseActionResult)
        self.assertEqual(len(controller.actions), 1)
        self.assertEqual(controller.actions[0].action, "click")
        self.assertEqual(controller.actions[0].x, 10)
        self.assertEqual(controller.actions[0].y, 20)
        self.assertEqual(controller.actions[0].button, "left")
        self.assertTrue(controller.actions[0].dry_run)

    def test_fake_backend_click_is_called_when_dry_run_false(self) -> None:
        backend = FakeMouseBackend()
        controller = MouseController(backend=backend, dry_run=False, clock=fixed_now)

        result = controller.click(10, 20, button="right")

        self.assertEqual(backend.clicks, [(10, 20, "right")])
        self.assertFalse(result.dry_run)

    def test_fake_backend_move_to_is_called_when_dry_run_false(self) -> None:
        backend = FakeMouseBackend()
        controller = MouseController(backend=backend, dry_run=False, clock=fixed_now)

        result = controller.move_to(10, 20)

        self.assertEqual(backend.moves, [(10, 20)])
        self.assertFalse(result.dry_run)

    def test_negative_x_coordinate_is_rejected(self) -> None:
        controller = MouseController(clock=fixed_now)

        with self.assertRaisesRegex(MouseControllerError, "x coordinate"):
            controller.click(-1, 20)

    def test_negative_y_coordinate_is_rejected(self) -> None:
        controller = MouseController(clock=fixed_now)

        with self.assertRaisesRegex(MouseControllerError, "y coordinate"):
            controller.move_to(10, -1)

    def test_invalid_button_is_rejected(self) -> None:
        controller = MouseController(clock=fixed_now)

        with self.assertRaisesRegex(MouseControllerError, "button"):
            controller.click(10, 20, button="primary")

    def test_backend_failure_raises_mouse_controller_error(self) -> None:
        controller = MouseController(
            backend=FakeMouseBackend(error=RuntimeError("backend down")),
            dry_run=False,
            clock=fixed_now,
        )

        with self.assertRaisesRegex(MouseControllerError, "Mouse click failed"):
            controller.click(10, 20)

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        controller = MouseController(clock=fixed_now)

        result = controller.click(10, 20, metadata=metadata)

        metadata["source"] = "changed"
        metadata["nested"]["value"] = 99
        result.metadata["nested"]["value"] = 2

        self.assertEqual(result.metadata["source"], "caller")
        self.assertEqual(metadata["nested"]["value"], 99)

    def test_module_import_does_not_require_pyautogui(self) -> None:
        module = importlib.import_module("fc_auto.automation.mouse_controller")

        self.assertIsNotNone(module.MouseController)
        self.assertNotIn("pyautogui", sys.modules)

    def test_dry_run_false_without_backend_is_rejected(self) -> None:
        controller = MouseController(dry_run=False, clock=fixed_now)

        with self.assertRaisesRegex(MouseControllerError, "injected backend"):
            controller.move_to(10, 20)

    def test_action_result_serializes_to_dict(self) -> None:
        result = MouseController(clock=fixed_now).click(
            10,
            20,
            button="middle",
            metadata={"purpose": "unit"},
        )

        data = result.to_dict()

        self.assertEqual(data["action"], "click")
        self.assertEqual(data["button"], "middle")
        self.assertEqual(data["timestamp"], fixed_now().isoformat())
        self.assertEqual(data["metadata"], {"purpose": "unit"})


if __name__ == "__main__":
    unittest.main()
