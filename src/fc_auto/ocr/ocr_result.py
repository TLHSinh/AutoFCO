from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fc_auto.domain.errors import OcrReadError


@dataclass(frozen=True, slots=True)
class OcrBoundingBox:
    x: int
    y: int
    width: int
    height: int
    text: str | None = None
    confidence: float | None = None

    def __post_init__(self) -> None:
        if self.x < 0 or self.y < 0:
            raise OcrReadError("OCR bounding box coordinates must be non-negative.")
        if self.width < 1 or self.height < 1:
            raise OcrReadError("OCR bounding box width and height must be greater than zero.")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise OcrReadError("OCR bounding box confidence must be between 0.0 and 1.0.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "text": self.text,
            "confidence": self.confidence,
        }


@dataclass(frozen=True, slots=True)
class OcrResult:
    raw_text: str
    normalized_text: str | None
    numeric_value: int | None
    confidence: float
    region_name: str
    engine_name: str | None = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    screenshot_path: str | Path | None = None
    bounding_boxes: tuple[OcrBoundingBox, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.raw_text, str):
            raise OcrReadError("OCR raw text must be a string.")
        if self.normalized_text is not None and not isinstance(self.normalized_text, str):
            raise OcrReadError("OCR normalized text must be a string when provided.")
        if self.numeric_value is not None and self.numeric_value < 0:
            raise OcrReadError("OCR numeric value must be non-negative when provided.")
        if not 0.0 <= self.confidence <= 1.0:
            raise OcrReadError("OCR confidence must be between 0.0 and 1.0.")
        if not self.region_name.strip():
            raise OcrReadError("OCR region name is required.")

        object.__setattr__(self, "region_name", self.region_name.strip())
        object.__setattr__(self, "engine_name", self.engine_name.strip() if self.engine_name else None)
        object.__setattr__(self, "metadata", deepcopy(self.metadata))
        object.__setattr__(self, "bounding_boxes", tuple(self.bounding_boxes))

    @property
    def screenshot_path_str(self) -> str | None:
        return str(self.screenshot_path) if self.screenshot_path is not None else None

    def meets_confidence(self, threshold: float) -> bool:
        if not 0.0 <= threshold <= 1.0:
            raise OcrReadError("OCR confidence threshold must be between 0.0 and 1.0.")
        return self.confidence >= threshold

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "numeric_value": self.numeric_value,
            "confidence": self.confidence,
            "region_name": self.region_name,
            "engine_name": self.engine_name,
            "timestamp": self._serialize_timestamp(self.timestamp),
            "screenshot_path": self.screenshot_path_str,
            "bounding_boxes": [box.to_dict() for box in self.bounding_boxes],
            "metadata": deepcopy(self.metadata),
        }

    def _serialize_timestamp(self, timestamp: datetime) -> str:
        if timestamp.tzinfo is None:
            return timestamp.replace(tzinfo=timezone.utc).isoformat()
        return timestamp.isoformat()
