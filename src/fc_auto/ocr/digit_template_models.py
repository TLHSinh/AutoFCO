from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any


REQUIRED_DIGIT_TEMPLATE_LABELS: tuple[str, ...] = (
    "0",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "comma",
    "B",
)
OPTIONAL_DIGIT_TEMPLATE_LABELS: tuple[str, ...] = ("M", "dot")
SUPPORTED_DIGIT_TEMPLATE_LABELS: tuple[str, ...] = (
    REQUIRED_DIGIT_TEMPLATE_LABELS + OPTIONAL_DIGIT_TEMPLATE_LABELS
)


class DigitTemplateRecognizerError(ValueError):
    """Raised when digit-template OCR input, templates, or output paths are invalid."""


BinaryPixels = tuple[tuple[int, ...], ...]


@dataclass(frozen=True, slots=True)
class DigitTemplateThresholds:
    min_score: float = 0.88
    min_margin: float = 0.06
    strict_labels: tuple[str, ...] = ("0", "5", "6", "9")
    strict_min_score: float = 0.92
    strict_min_margin: float = 0.08

    def __post_init__(self) -> None:
        _validate_probability(self.min_score, "min_score")
        _validate_probability(self.min_margin, "min_margin")
        _validate_probability(self.strict_min_score, "strict_min_score")
        _validate_probability(self.strict_min_margin, "strict_min_margin")
        if not self.strict_labels:
            raise DigitTemplateRecognizerError("strict_labels must contain at least one label.")
        for label in self.strict_labels:
            if label not in SUPPORTED_DIGIT_TEMPLATE_LABELS:
                raise DigitTemplateRecognizerError(f"Unsupported strict label: {label}.")

    def limits_for(self, label: str) -> tuple[float, float]:
        if label in self.strict_labels:
            return self.strict_min_score, self.strict_min_margin
        return self.min_score, self.min_margin


@dataclass(frozen=True, slots=True)
class DigitTemplateImage:
    label: str
    width: int
    height: int
    pixels: BinaryPixels
    source_path: str

    def __post_init__(self) -> None:
        if self.label not in SUPPORTED_DIGIT_TEMPLATE_LABELS:
            raise DigitTemplateRecognizerError(f"Unsupported template label: {self.label}.")
        _validate_binary_pixels(self.pixels)
        if self.width != len(self.pixels[0]) or self.height != len(self.pixels):
            raise DigitTemplateRecognizerError("Template dimensions do not match pixel data.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "width": self.width,
            "height": self.height,
            "source_path": self.source_path,
        }


@dataclass(frozen=True, slots=True)
class DigitTemplateLibrary:
    template_dir: str
    target_id: str
    templates: tuple[DigitTemplateImage, ...]
    metric: str = "binary_mask_similarity"

    def __post_init__(self) -> None:
        if not self.target_id.strip():
            raise DigitTemplateRecognizerError("target_id is required.")
        labels = {template.label for template in self.templates}
        missing = [label for label in REQUIRED_DIGIT_TEMPLATE_LABELS if label not in labels]
        if missing:
            raise DigitTemplateRecognizerError(
                f"Missing required digit-template labels for {self.target_id}: {', '.join(missing)}."
            )

    def templates_for_label(self, label: str) -> tuple[DigitTemplateImage, ...]:
        return tuple(template for template in self.templates if template.label == label)

    @property
    def labels(self) -> tuple[str, ...]:
        return tuple(
            label for label in SUPPORTED_DIGIT_TEMPLATE_LABELS if self.templates_for_label(label)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "template_dir": self.template_dir,
            "target_id": self.target_id,
            "metric": self.metric,
            "templates": [template.to_dict() for template in self.templates],
        }


@dataclass(frozen=True, slots=True)
class DigitBoundingBox:
    x: int
    y: int
    width: int
    height: int

    def to_dict(self) -> dict[str, int]:
        return {
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
        }


@dataclass(frozen=True, slots=True)
class DigitCharacterDiagnostic:
    index: int
    best_label: str
    best_score: float
    second_label: str | None
    second_score: float | None
    margin: float
    bbox: DigitBoundingBox
    accepted: bool
    min_score: float
    min_margin: float
    failure_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "best_label": self.best_label,
            "best_score": self.best_score,
            "second_label": self.second_label,
            "second_score": self.second_score,
            "margin": self.margin,
            "bbox": self.bbox.to_dict(),
            "accepted": self.accepted,
            "min_score": self.min_score,
            "min_margin": self.min_margin,
            "failure_reason": self.failure_reason,
        }


@dataclass(frozen=True, slots=True)
class DigitTemplateRecognitionResult:
    target_id: str
    image_path: str | None
    recognized_text: str
    normalized_base_value: int | None
    valid: bool
    confidence: float
    per_character: tuple[DigitCharacterDiagnostic, ...] = field(default_factory=tuple)
    failure_reason: str | None = None
    metric: str = "binary_mask_similarity"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence <= 1.0:
            raise DigitTemplateRecognizerError("Recognition confidence must be between 0.0 and 1.0.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "image_path": self.image_path,
            "recognized_text": self.recognized_text,
            "normalized_base_value": self.normalized_base_value,
            "valid": self.valid,
            "confidence": self.confidence,
            "per_character": [diagnostic.to_dict() for diagnostic in self.per_character],
            "failure_reason": self.failure_reason,
            "metric": self.metric,
            "metadata": deepcopy(self.metadata),
        }


def label_to_text(label: str) -> str:
    if label == "comma":
        return ","
    if label == "dot":
        return "."
    if label in SUPPORTED_DIGIT_TEMPLATE_LABELS:
        return label
    raise DigitTemplateRecognizerError(f"Unsupported recognized label: {label}.")


def text_to_labels(text: str) -> tuple[str, ...]:
    labels: list[str] = []
    for char in text:
        if char == ",":
            labels.append("comma")
        elif char in "0123456789BM":
            labels.append(char)
        elif char == ".":
            labels.append("dot")
        else:
            labels.append("<invalid>")
    return tuple(labels)


def _validate_probability(value: float, name: str) -> None:
    if not isinstance(value, (float, int)) or isinstance(value, bool):
        raise DigitTemplateRecognizerError(f"{name} must be numeric.")
    if not 0.0 <= float(value) <= 1.0:
        raise DigitTemplateRecognizerError(f"{name} must be between 0.0 and 1.0.")


def _validate_binary_pixels(pixels: BinaryPixels) -> None:
    if not pixels or not pixels[0]:
        raise DigitTemplateRecognizerError("Binary pixel matrix cannot be empty.")
    width = len(pixels[0])
    for row in pixels:
        if len(row) != width:
            raise DigitTemplateRecognizerError("Binary pixel rows must have equal width.")
        for pixel in row:
            if pixel not in {0, 1}:
                raise DigitTemplateRecognizerError("Binary pixels must be 0 or 1.")
