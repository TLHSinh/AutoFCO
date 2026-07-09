from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, field
import importlib
from pathlib import Path
from typing import Any

from fc_auto.domain.errors import TemplateMatcherError
from fc_auto.safety.region_guard import SafeRegion


PixelMatrix = tuple[tuple[int, ...], ...]


@dataclass(frozen=True, slots=True)
class TemplateImage:
    name: str
    width: int
    height: int
    pixels: PixelMatrix
    source_path: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise TemplateMatcherError("Template name is required.")
        _validate_pixels(self.pixels, label=f"template {self.name!r}")
        if self.width != len(self.pixels[0]) or self.height != len(self.pixels):
            raise TemplateMatcherError("Template dimensions do not match pixel data.")
        object.__setattr__(self, "name", self.name.strip())

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "width": self.width,
            "height": self.height,
            "source_path": self.source_path,
        }


@dataclass(frozen=True, slots=True)
class SearchRegion:
    x: int
    y: int
    width: int
    height: int
    region_id: str | None = None

    def __post_init__(self) -> None:
        if not all(isinstance(value, int) and not isinstance(value, bool) for value in (self.x, self.y, self.width, self.height)):
            raise TemplateMatcherError("Search region coordinates and size must be integers.")
        if self.x < 0 or self.y < 0:
            raise TemplateMatcherError("Search region x and y must be non-negative.")
        if self.width < 1 or self.height < 1:
            raise TemplateMatcherError("Search region width and height must be greater than zero.")
        if self.region_id is not None and not isinstance(self.region_id, str):
            raise TemplateMatcherError("Search region id must be a string when provided.")

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def to_dict(self) -> dict[str, object]:
        return {
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "region_id": self.region_id,
        }


@dataclass(frozen=True, slots=True)
class TemplateMatchResult:
    matched: bool
    score: float
    template_name: str
    x: int | None
    y: int | None
    width: int
    height: int
    center_x: int | None
    center_y: int | None
    threshold: float
    search_region: SearchRegion | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _validate_threshold(self.threshold)
        if not 0.0 <= self.score <= 1.0:
            raise TemplateMatcherError("Template match score must be between 0.0 and 1.0.")
        if not isinstance(self.template_name, str) or not self.template_name.strip():
            raise TemplateMatcherError("Template match result requires a template name.")
        if self.width < 1 or self.height < 1:
            raise TemplateMatcherError("Template match result width and height must be positive.")
        object.__setattr__(self, "template_name", self.template_name.strip())
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, object]:
        return {
            "matched": self.matched,
            "score": self.score,
            "template_name": self.template_name,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "center_x": self.center_x,
            "center_y": self.center_y,
            "threshold": self.threshold,
            "search_region": self.search_region.to_dict() if self.search_region else None,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class TemplateMatcher:
    template_base_dir: Path | str = Path("assets/templates/fc_online")
    default_threshold: float = 0.95

    def __post_init__(self) -> None:
        self.template_base_dir = Path(self.template_base_dir)
        _validate_threshold(self.default_threshold)

    def load_template(self, template: Path | str | TemplateImage | PixelMatrix) -> TemplateImage:
        if isinstance(template, TemplateImage):
            return template
        if isinstance(template, (str, Path)):
            path = self._resolve_template_path(template)
            pixels = _load_pixels_from_path(path, label="template")
            return TemplateImage(
                name=path.name,
                width=len(pixels[0]),
                height=len(pixels),
                pixels=pixels,
                source_path=str(path),
            )
        pixels = _normalize_pixel_matrix(template, label="template")
        return TemplateImage(
            name="generated_template",
            width=len(pixels[0]),
            height=len(pixels),
            pixels=pixels,
        )

    def match(
        self,
        target_image: Path | str | PixelMatrix | object,
        template: Path | str | TemplateImage | PixelMatrix,
        *,
        threshold: float | None = None,
        search_region: SearchRegion | SafeRegion | Mapping[str, Any] | Sequence[int] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> TemplateMatchResult:
        threshold_value = self.default_threshold if threshold is None else threshold
        _validate_threshold(threshold_value)
        template_image = self.load_template(template)
        target_pixels = _load_target_pixels(target_image)
        target_width = len(target_pixels[0])
        target_height = len(target_pixels)
        region = _normalize_search_region(
            search_region,
            target_width=target_width,
            target_height=target_height,
        )

        if template_image.width > region.width or template_image.height > region.height:
            raise TemplateMatcherError(
                f"Template {template_image.name!r} is larger than the target search area."
            )

        best_score = -1.0
        best_x = region.x
        best_y = region.y
        last_x = region.right - template_image.width
        last_y = region.bottom - template_image.height
        for y in range(region.y, last_y + 1):
            for x in range(region.x, last_x + 1):
                score = _score_at(
                    target_pixels,
                    template_image.pixels,
                    x=x,
                    y=y,
                )
                if score > best_score:
                    best_score = score
                    best_x = x
                    best_y = y
                    if score == 1.0:
                        break
            if best_score == 1.0:
                break

        matched = best_score >= threshold_value
        result_metadata = deepcopy(metadata) if metadata is not None else {}
        result_metadata["template"] = template_image.to_dict()
        return TemplateMatchResult(
            matched=matched,
            score=round(best_score, 6),
            template_name=template_image.name,
            x=best_x if matched else None,
            y=best_y if matched else None,
            width=template_image.width,
            height=template_image.height,
            center_x=best_x + template_image.width // 2 if matched else None,
            center_y=best_y + template_image.height // 2 if matched else None,
            threshold=threshold_value,
            search_region=region,
            metadata=result_metadata,
        )

    def _resolve_template_path(self, template: Path | str) -> Path:
        path = Path(template)
        if not path.is_absolute() and not path.exists():
            path = self.template_base_dir / path
        return path


def _load_target_pixels(target_image: Path | str | PixelMatrix | object) -> PixelMatrix:
    if isinstance(target_image, (str, Path)):
        return _load_pixels_from_path(Path(target_image), label="target image")
    return _normalize_pixel_matrix(target_image, label="target image")


def _load_pixels_from_path(path: Path, *, label: str) -> PixelMatrix:
    if not path.exists():
        raise TemplateMatcherError(f"{label.capitalize()} file does not exist: {path}.")
    if not path.is_file():
        raise TemplateMatcherError(f"{label.capitalize()} path is not a file: {path}.")
    if path.stat().st_size <= 0:
        raise TemplateMatcherError(f"{label.capitalize()} file is empty: {path}.")

    try:
        return _load_pixels_with_pillow(path)
    except ModuleNotFoundError:
        return _load_pixels_with_cv2(path)
    except TemplateMatcherError:
        raise
    except Exception as exc:
        raise TemplateMatcherError(f"{label.capitalize()} file is not a supported image: {path}.") from exc


def _load_pixels_with_pillow(path: Path) -> PixelMatrix:
    image_module = importlib.import_module("PIL.Image")
    with image_module.open(path) as image:
        return _pixels_from_pillow_image(image)


def _load_pixels_with_cv2(path: Path) -> PixelMatrix:
    try:
        cv2 = importlib.import_module("cv2")
    except ModuleNotFoundError as exc:
        raise TemplateMatcherError(
            "No supported image loader is available. Install Pillow or OpenCV."
        ) from exc
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise TemplateMatcherError(f"Image file is not a supported image: {path}.")
    return _normalize_pixel_matrix(image.tolist(), label="image")


def _normalize_pixel_matrix(value: object, *, label: str) -> PixelMatrix:
    if hasattr(value, "convert") and hasattr(value, "size"):
        return _pixels_from_pillow_image(value)
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise TemplateMatcherError(f"{label.capitalize()} must be an image path or pixel matrix.")
    rows: list[tuple[int, ...]] = []
    width: int | None = None
    for raw_row in value:
        if not isinstance(raw_row, Sequence) or isinstance(raw_row, (str, bytes, bytearray)):
            raise TemplateMatcherError(f"{label.capitalize()} pixel rows must be sequences.")
        row = tuple(_normalize_pixel(pixel, label=label) for pixel in raw_row)
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise TemplateMatcherError(f"{label.capitalize()} pixel rows must have equal width.")
        rows.append(row)
    pixels = tuple(rows)
    _validate_pixels(pixels, label=label)
    return pixels


def _pixels_from_pillow_image(image: object) -> PixelMatrix:
    grayscale = image.convert("L")
    width, height = grayscale.size
    raw_pixels = list(grayscale.getdata())
    return tuple(
        tuple(int(raw_pixels[(y * width) + x]) for x in range(width))
        for y in range(height)
    )


def _validate_pixels(pixels: PixelMatrix, *, label: str) -> None:
    if not pixels or not pixels[0]:
        raise TemplateMatcherError(f"{label.capitalize()} cannot be empty.")
    width = len(pixels[0])
    for row in pixels:
        if len(row) != width:
            raise TemplateMatcherError(f"{label.capitalize()} pixel rows must have equal width.")
        for pixel in row:
            _normalize_pixel(pixel, label=label)


def _normalize_pixel(pixel: object, *, label: str) -> int:
    if not isinstance(pixel, int) or isinstance(pixel, bool) or not 0 <= pixel <= 255:
        raise TemplateMatcherError(f"{label.capitalize()} pixels must be integers from 0 to 255.")
    return pixel


def _normalize_search_region(
    search_region: SearchRegion | SafeRegion | Mapping[str, Any] | Sequence[int] | None,
    *,
    target_width: int,
    target_height: int,
) -> SearchRegion:
    if search_region is None:
        region = SearchRegion(x=0, y=0, width=target_width, height=target_height)
    elif isinstance(search_region, SearchRegion):
        region = search_region
    elif isinstance(search_region, SafeRegion):
        region = SearchRegion(
            x=search_region.x,
            y=search_region.y,
            width=search_region.width,
            height=search_region.height,
            region_id=search_region.region_id,
        )
    elif isinstance(search_region, Mapping):
        try:
            region = SearchRegion(
                x=search_region["x"],
                y=search_region["y"],
                width=search_region["width"],
                height=search_region["height"],
                region_id=search_region.get("region_id"),
            )
        except KeyError as exc:
            raise TemplateMatcherError(f"Search region is missing {exc.args[0]!r}.") from exc
    elif isinstance(search_region, Sequence) and not isinstance(search_region, (str, bytes, bytearray)):
        if len(search_region) != 4:
            raise TemplateMatcherError("Search region sequence must contain x, y, width, height.")
        region = SearchRegion(
            x=search_region[0],
            y=search_region[1],
            width=search_region[2],
            height=search_region[3],
        )
    else:
        raise TemplateMatcherError("Unsupported search region definition.")

    if region.right > target_width or region.bottom > target_height:
        raise TemplateMatcherError("Search region must be inside target image bounds.")
    return region


def _validate_threshold(threshold: float) -> None:
    if not isinstance(threshold, (float, int)) or isinstance(threshold, bool):
        raise TemplateMatcherError("Template match threshold must be numeric.")
    if not 0.0 <= float(threshold) <= 1.0:
        raise TemplateMatcherError("Template match threshold must be between 0.0 and 1.0.")


def _score_at(target: PixelMatrix, template: PixelMatrix, *, x: int, y: int) -> float:
    total_difference = 0
    max_difference = 255 * len(template) * len(template[0])
    for row_index, template_row in enumerate(template):
        target_row = target[y + row_index]
        for column_index, template_pixel in enumerate(template_row):
            total_difference += abs(target_row[x + column_index] - template_pixel)
    return 1.0 - (total_difference / max_difference)
