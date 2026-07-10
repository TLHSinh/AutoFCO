from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.domain.errors import SuppliedImageOcrError


SUPPORTED_OCR_PREPROCESSING_MODES = (
    "none",
    "grayscale",
    "scale_2x",
    "scale_3x",
    "grayscale_scale_2x",
    "threshold",
    "grayscale_threshold",
    "contrast_enhance",
)


@dataclass(frozen=True, slots=True)
class OcrPreprocessingResult:
    mode: str
    frame: ImageFrame
    original_width: int
    original_height: int
    output_width: int
    output_height: int
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "mode", normalize_preprocessing_mode(self.mode))
        if not isinstance(self.frame, ImageFrame):
            raise SuppliedImageOcrError("OCR preprocessing result requires an ImageFrame.")
        for field_name in ("original_width", "original_height", "output_width", "output_height"):
            value = getattr(self, field_name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise SuppliedImageOcrError(f"{field_name} must be a positive integer.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "original_width": self.original_width,
            "original_height": self.original_height,
            "output_width": self.output_width,
            "output_height": self.output_height,
            "pixel_format": self.frame.pixel_format,
            "metadata": deepcopy(self.metadata),
        }


class OcrPreprocessor:
    def apply(self, frame: ImageFrame, mode: str = "none") -> OcrPreprocessingResult:
        if not isinstance(frame, ImageFrame):
            raise SuppliedImageOcrError("OCR preprocessing requires an ImageFrame.")

        clean_mode = normalize_preprocessing_mode(mode)
        processed = self._apply_mode(frame, clean_mode)
        processed = self._with_metadata(processed, source=frame, mode=clean_mode)
        return OcrPreprocessingResult(
            mode=clean_mode,
            frame=processed,
            original_width=frame.width,
            original_height=frame.height,
            output_width=processed.width,
            output_height=processed.height,
            metadata={
                "mode": clean_mode,
                "original_pixel_format": frame.pixel_format,
                "output_pixel_format": processed.pixel_format,
                "in_memory_only": True,
            },
        )

    def _apply_mode(self, frame: ImageFrame, mode: str) -> ImageFrame:
        if mode == "none":
            return self._copy_frame(frame)
        if mode == "grayscale":
            return self._to_grayscale(frame)
        if mode == "scale_2x":
            return self._scale(frame, 2)
        if mode == "scale_3x":
            return self._scale(frame, 3)
        if mode == "grayscale_scale_2x":
            return self._scale(self._to_grayscale(frame), 2)
        if mode == "threshold":
            return self._threshold(frame)
        if mode == "grayscale_threshold":
            return self._threshold(self._to_grayscale(frame))
        if mode == "contrast_enhance":
            return self._contrast_enhance(frame)
        raise SuppliedImageOcrError(f"Unsupported OCR preprocessing mode {mode!r}.")

    def _copy_frame(self, frame: ImageFrame) -> ImageFrame:
        return ImageFrame(
            data=bytes(frame.data),
            width=frame.width,
            height=frame.height,
            timestamp=frame.timestamp,
            pixel_format=frame.pixel_format,
            metadata=deepcopy(frame.metadata),
        )

    def _to_grayscale(self, frame: ImageFrame) -> ImageFrame:
        pixels = self._iter_luminance(frame)
        return ImageFrame(
            data=bytes(pixels),
            width=frame.width,
            height=frame.height,
            timestamp=frame.timestamp,
            pixel_format="L",
            metadata=deepcopy(frame.metadata),
        )

    def _threshold(self, frame: ImageFrame) -> ImageFrame:
        pixels = (255 if value >= 128 else 0 for value in self._iter_luminance(frame))
        return ImageFrame(
            data=bytes(pixels),
            width=frame.width,
            height=frame.height,
            timestamp=frame.timestamp,
            pixel_format="L",
            metadata=deepcopy(frame.metadata),
        )

    def _contrast_enhance(self, frame: ImageFrame) -> ImageFrame:
        enhanced = (
            _clamp_int(128 + ((value - 128) * 3 // 2))
            for value in self._iter_luminance(frame)
        )
        return ImageFrame(
            data=bytes(enhanced),
            width=frame.width,
            height=frame.height,
            timestamp=frame.timestamp,
            pixel_format="L",
            metadata=deepcopy(frame.metadata),
        )

    def _scale(self, frame: ImageFrame, factor: int) -> ImageFrame:
        channels = _channels_for_format(frame.pixel_format)
        source_row_size = frame.width * channels
        if len(frame.data) != source_row_size * frame.height:
            raise SuppliedImageOcrError("ImageFrame byte length does not match dimensions and pixel format.")

        scaled_rows = bytearray()
        for row_index in range(frame.height):
            row_start = row_index * source_row_size
            source_row = frame.data[row_start : row_start + source_row_size]
            expanded_row = bytearray()
            for pixel_start in range(0, len(source_row), channels):
                pixel = source_row[pixel_start : pixel_start + channels]
                expanded_row.extend(pixel * factor)
            for _ in range(factor):
                scaled_rows.extend(expanded_row)

        return ImageFrame(
            data=bytes(scaled_rows),
            width=frame.width * factor,
            height=frame.height * factor,
            timestamp=frame.timestamp,
            pixel_format=frame.pixel_format,
            metadata=deepcopy(frame.metadata),
        )

    def _iter_luminance(self, frame: ImageFrame) -> list[int]:
        channels = _channels_for_format(frame.pixel_format)
        expected_size = frame.width * frame.height * channels
        if len(frame.data) != expected_size:
            raise SuppliedImageOcrError("ImageFrame byte length does not match dimensions and pixel format.")

        pixel_format = frame.pixel_format.upper()
        luminance_values: list[int] = []
        for index in range(0, len(frame.data), channels):
            pixel = frame.data[index : index + channels]
            if pixel_format in {"L", "GRAY"}:
                luminance_values.append(pixel[0])
                continue
            if pixel_format in {"RGB", "RGBA"}:
                r, g, b = pixel[0], pixel[1], pixel[2]
            else:
                b, g, r = pixel[0], pixel[1], pixel[2]
            luminance_values.append((299 * r + 587 * g + 114 * b) // 1000)
        return luminance_values

    def _with_metadata(self, frame: ImageFrame, *, source: ImageFrame, mode: str) -> ImageFrame:
        metadata = deepcopy(frame.metadata)
        metadata["preprocessing"] = {
            "mode": mode,
            "original_width": source.width,
            "original_height": source.height,
            "output_width": frame.width,
            "output_height": frame.height,
            "in_memory_only": True,
        }
        return ImageFrame(
            data=frame.data,
            width=frame.width,
            height=frame.height,
            timestamp=frame.timestamp,
            pixel_format=frame.pixel_format,
            metadata=metadata,
        )


def normalize_preprocessing_mode(mode: str) -> str:
    if not isinstance(mode, str) or not mode.strip():
        raise SuppliedImageOcrError("OCR preprocessing mode must be a non-empty string.")
    clean = mode.strip().lower()
    aliases = {
        "gray": "grayscale",
        "grey": "grayscale",
        "2x": "scale_2x",
        "3x": "scale_3x",
        "gray_2x": "grayscale_scale_2x",
        "grey_2x": "grayscale_scale_2x",
        "binary": "threshold",
    }
    clean = aliases.get(clean, clean)
    if clean not in SUPPORTED_OCR_PREPROCESSING_MODES:
        raise SuppliedImageOcrError(f"Unsupported OCR preprocessing mode {mode!r}.")
    return clean


def expand_preprocessing_modes(mode: str, *, compare: bool = False) -> tuple[str, ...]:
    if compare:
        return SUPPORTED_OCR_PREPROCESSING_MODES
    clean = mode.strip().lower() if isinstance(mode, str) else mode
    if clean == "all":
        return SUPPORTED_OCR_PREPROCESSING_MODES
    return (normalize_preprocessing_mode(mode),)


def _channels_for_format(pixel_format: str) -> int:
    formats = {
        "BGRA": 4,
        "RGBA": 4,
        "BGR": 3,
        "RGB": 3,
        "GRAY": 1,
        "L": 1,
    }
    clean = pixel_format.upper()
    try:
        return formats[clean]
    except KeyError as exc:
        raise SuppliedImageOcrError(f"Unsupported pixel format for OCR preprocessing: {pixel_format}.") from exc


def _clamp_int(value: int) -> int:
    return max(0, min(255, int(value)))
