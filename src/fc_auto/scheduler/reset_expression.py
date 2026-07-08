from __future__ import annotations

from fc_auto.domain.enums import HourType
from fc_auto.domain.value_objects import ResetExpression


def hour_type_from_code(code: str) -> HourType:
    if code == "L":
        return HourType.ODD
    if code == "C":
        return HourType.EVEN
    raise ValueError(f"Unsupported reset hour code: {code}")


def hour_matches(hour: int, hour_type: HourType) -> bool:
    return hour % 2 == (1 if hour_type == HourType.ODD else 0)


def candidate_hours(hour_type: HourType) -> list[int]:
    return [hour for hour in range(24) if hour_matches(hour, hour_type)]


__all__ = ["ResetExpression", "candidate_hours", "hour_matches", "hour_type_from_code"]
