from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from fc_auto.domain.enums import HourType
from fc_auto.domain.errors import ConfigValidationError, ResetExpressionError


@dataclass(frozen=True, slots=True)
class Point:
    x: int
    y: int

    def __post_init__(self) -> None:
        if self.x < 0 or self.y < 0:
            raise ConfigValidationError("Point coordinates must be non-negative.")


@dataclass(frozen=True, slots=True)
class Size:
    width: int
    height: int

    def __post_init__(self) -> None:
        if self.width < 1 or self.height < 1:
            raise ConfigValidationError("Size width and height must be greater than zero.")


@dataclass(frozen=True, slots=True)
class Region:
    name: str
    x: int
    y: int
    width: int
    height: int

    def __post_init__(self) -> None:
        if not self.name:
            raise ConfigValidationError("Region name is required.")
        if self.x < 0 or self.y < 0:
            raise ConfigValidationError("Region coordinates must be non-negative.")
        if self.width < 1 or self.height < 1:
            raise ConfigValidationError("Region width and height must be greater than zero.")

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height


@dataclass(frozen=True, slots=True)
class ResetExpression:
    hour_type: HourType
    minute: int
    raw: str

    def __post_init__(self) -> None:
        if self.minute < 0 or self.minute > 59:
            raise ResetExpressionError("Reset expression minute must be between 00 and 59.")
        if not self.raw:
            raise ResetExpressionError("Reset expression raw value is required.")


@dataclass(frozen=True, slots=True)
class ResetWindow:
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.end <= self.start:
            raise ConfigValidationError("Reset window end must be after start.")

    def contains(self, moment: datetime) -> bool:
        return self.start <= moment <= self.end
