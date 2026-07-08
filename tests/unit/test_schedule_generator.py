from datetime import date
import unittest

from fc_auto.scheduler.schedule_generator import ScheduleGenerator


class ScheduleGeneratorTests(unittest.TestCase):
    def test_generate_l55_to_c15_crossing_midnight(self) -> None:
        windows = ScheduleGenerator().generate_daily_windows("L-55", "C-15", date(2026, 7, 8))

        self.assertEqual(windows[0].start.hour, 1)
        self.assertEqual(windows[0].start.minute, 55)
        self.assertEqual(windows[0].end.hour, 2)
        self.assertEqual(windows[0].end.minute, 15)
        self.assertEqual(windows[-1].start.hour, 23)
        self.assertEqual(windows[-1].end.day, 9)
        self.assertEqual(windows[-1].end.hour, 0)

    def test_generate_c00_to_c30_same_even_hour(self) -> None:
        windows = ScheduleGenerator().generate_daily_windows("C-00", "C-30", date(2026, 7, 8))

        self.assertEqual(windows[0].start.hour, 0)
        self.assertEqual(windows[0].end.hour, 0)
        self.assertEqual(windows[0].end.minute, 30)
        self.assertEqual(windows[-1].start.hour, 22)


if __name__ == "__main__":
    unittest.main()
