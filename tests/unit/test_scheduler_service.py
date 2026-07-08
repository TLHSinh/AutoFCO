from datetime import datetime
import unittest

from fc_auto.scheduler.clock import FixedClock
from fc_auto.scheduler.scheduler_service import SchedulerService


class SchedulerServiceTests(unittest.TestCase):
    def test_detects_inside_active_window(self) -> None:
        service = SchedulerService(clock=FixedClock(datetime(2026, 7, 8, 14, 0)))

        self.assertTrue(service.is_inside_window("L-55", "C-15"))

    def test_detects_outside_active_window(self) -> None:
        service = SchedulerService(clock=FixedClock(datetime(2026, 7, 8, 14, 30)))

        self.assertFalse(service.is_inside_window("L-55", "C-15"))

    def test_handles_crossing_midnight(self) -> None:
        service = SchedulerService(clock=FixedClock(datetime(2026, 7, 9, 0, 10)))

        current = service.current_window("L-55", "C-15")

        self.assertIsNotNone(current)
        self.assertEqual(current.start.hour, 23)


if __name__ == "__main__":
    unittest.main()
