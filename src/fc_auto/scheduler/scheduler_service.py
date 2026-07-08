from __future__ import annotations

from datetime import timedelta

from fc_auto.domain.value_objects import ResetWindow
from fc_auto.scheduler.clock import Clock
from fc_auto.scheduler.schedule_generator import ScheduleGenerator


class SchedulerService:
    def __init__(self, clock: Clock | None = None, generator: ScheduleGenerator | None = None) -> None:
        self.clock = clock or Clock()
        self.generator = generator or ScheduleGenerator()

    def current_window(self, reset_start: str, reset_end: str) -> ResetWindow | None:
        now = self.clock.now()
        for window in self._nearby_windows(reset_start, reset_end):
            if window.contains(now):
                return window
        return None

    def next_window(self, reset_start: str, reset_end: str) -> ResetWindow:
        now = self.clock.now()
        future_windows = [window for window in self._nearby_windows(reset_start, reset_end) if window.start > now]
        if not future_windows:
            raise RuntimeError("No future reset window could be generated.")
        return min(future_windows, key=lambda window: window.start)

    def is_inside_window(self, reset_start: str, reset_end: str) -> bool:
        return self.current_window(reset_start, reset_end) is not None

    def _nearby_windows(self, reset_start: str, reset_end: str) -> list[ResetWindow]:
        today = self.clock.now().date()
        windows: list[ResetWindow] = []
        for offset in (-1, 0, 1):
            windows.extend(
                self.generator.generate_daily_windows(reset_start, reset_end, today + timedelta(days=offset))
            )
        return windows
