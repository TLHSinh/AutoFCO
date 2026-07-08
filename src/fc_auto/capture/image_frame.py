from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True, slots=True)
class ImageFrame:
    data: bytes
    width: int
    height: int
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    pixel_format: str = "BGRA"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.data, bytes):
            raise TypeError("ImageFrame data must be bytes.")
        if self.width < 1:
            raise ValueError("ImageFrame width must be greater than zero.")
        if self.height < 1:
            raise ValueError("ImageFrame height must be greater than zero.")
        if not self.pixel_format:
            raise ValueError("ImageFrame pixel format is required.")
