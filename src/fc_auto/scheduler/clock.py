from __future__ import annotations

from datetime import datetime


class Clock:
    def now(self) -> datetime:
        return datetime.now()


class FixedClock(Clock):
    def __init__(self, fixed_now: datetime) -> None:
        self.fixed_now = fixed_now

    def now(self) -> datetime:
        return self.fixed_now
