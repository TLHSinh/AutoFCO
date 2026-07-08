from __future__ import annotations

from datetime import date, datetime, timedelta

from fc_auto.domain.value_objects import ResetExpression, ResetWindow
from fc_auto.scheduler.reset_expression import candidate_hours, hour_matches
from fc_auto.scheduler.reset_window_parser import ResetWindowParser


class ScheduleGenerator:
    def __init__(self, parser: ResetWindowParser | None = None) -> None:
        self.parser = parser or ResetWindowParser()

    def generate_daily_windows(
        self,
        start_expression: str | ResetExpression,
        end_expression: str | ResetExpression,
        target_date: date,
    ) -> list[ResetWindow]:
        start = self._ensure_expression(start_expression)
        end = self._ensure_expression(end_expression)
        return [self._build_window(start_hour, start, end, target_date) for start_hour in candidate_hours(start.hour_type)]

    def _ensure_expression(self, expression: str | ResetExpression) -> ResetExpression:
        if isinstance(expression, ResetExpression):
            return expression
        return self.parser.parse(expression)

    def _build_window(
        self,
        start_hour: int,
        start_expression: ResetExpression,
        end_expression: ResetExpression,
        target_date: date,
    ) -> ResetWindow:
        start_at = datetime.combine(target_date, datetime.min.time()).replace(
            hour=start_hour,
            minute=start_expression.minute,
        )
        end_hour = self._resolve_end_hour(start_hour, end_expression)
        end_day_offset = 1 if end_hour < start_hour else 0
        end_at = datetime.combine(target_date + timedelta(days=end_day_offset), datetime.min.time()).replace(
            hour=end_hour,
            minute=end_expression.minute,
        )
        if end_at <= start_at:
            end_at += timedelta(hours=2)
        return ResetWindow(start=start_at, end=end_at)

    def _resolve_end_hour(self, start_hour: int, end_expression: ResetExpression) -> int:
        for offset in range(3):
            candidate = (start_hour + offset) % 24
            if hour_matches(candidate, end_expression.hour_type):
                return candidate
        raise ValueError("Unable to resolve reset window end hour.")
