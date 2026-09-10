from __future__ import annotations

import csv
from dataclasses import dataclass
import importlib
import json
from pathlib import Path
import re
from time import perf_counter
from typing import Any, Sequence

from fc_auto.domain.errors import PriceParseError
from fc_auto.ocr.digit_template_models import (
    BinaryPixels,
    DigitBoundingBox,
    DigitCharacterDiagnostic,
    DigitTemplateImage,
    DigitTemplateLibrary,
    DigitTemplateRecognitionResult,
    DigitTemplateRecognizerError,
    DigitTemplateThresholds,
    OPTIONAL_DIGIT_TEMPLATE_LABELS,
    REQUIRED_DIGIT_TEMPLATE_LABELS,
    label_to_text,
    text_to_labels,
)
from fc_auto.ocr.price_parser import PriceParser


BUY_MAX_PRICE_RE = re.compile(
    r"^(?:\d{1,3}(?:,\d{3})+|\d{1,3}(?:\.\d{1,2})?)[BM]$"
)
_PROTECTED_OUTPUT_PARTS = {"assets", "configs", "src", "tests", "templates"}


@dataclass(frozen=True, slots=True)
class PreprocessedGlyph:
    pixels: BinaryPixels
    bbox: DigitBoundingBox
    threshold: int
    foreground_polarity: str

    @property
    def width(self) -> int:
        return len(self.pixels[0]) if self.pixels else 0

    @property
    def height(self) -> int:
        return len(self.pixels)


@dataclass(frozen=True, slots=True)
class BenchmarkLabel:
    file: str
    target_id: str
    expected_text: str
    expected_base_value: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "target_id": self.target_id,
            "expected_text": self.expected_text,
            "expected_base_value": self.expected_base_value,
        }


@dataclass(frozen=True, slots=True)
class DigitTemplateBenchmarkReport:
    total_images: int
    exact_text_matches: int
    exact_base_value_matches: int
    exact_text_accuracy: float
    exact_base_value_accuracy: float
    false_accept_count: int
    no_read_count: int
    ambiguous_count: int
    invalid_format_count: int
    parse_failure_count: int
    average_latency_ms: float
    p95_latency_ms: float
    per_label_confusion: dict[str, dict[str, int]]
    failure_examples: tuple[dict[str, Any], ...]
    results: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_images": self.total_images,
            "exact_text_matches": self.exact_text_matches,
            "exact_base_value_matches": self.exact_base_value_matches,
            "exact_text_accuracy": self.exact_text_accuracy,
            "exact_base_value_accuracy": self.exact_base_value_accuracy,
            "false_accept_count": self.false_accept_count,
            "no_read_count": self.no_read_count,
            "ambiguous_count": self.ambiguous_count,
            "invalid_format_count": self.invalid_format_count,
            "parse_failure_count": self.parse_failure_count,
            "average_latency_ms": self.average_latency_ms,
            "p95_latency_ms": self.p95_latency_ms,
            "per_label_confusion": self.per_label_confusion,
            "failure_examples": list(self.failure_examples),
            "results": list(self.results),
        }


@dataclass(frozen=True, slots=True)
class DigitTemplateThresholdSweepSummary:
    threshold: float
    accepted_count: int
    accepted_correct_text_count: int
    accepted_correct_base_value_count: int
    false_accept_count: int
    no_read_count: int
    exact_text_accuracy: float
    exact_base_value_accuracy: float
    lowest_correct_confidence: float | None
    highest_incorrect_confidence: float | None
    worst_accepted_confidence: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "threshold": self.threshold,
            "accepted_count": self.accepted_count,
            "accepted_correct_text_count": self.accepted_correct_text_count,
            "accepted_correct_base_value_count": self.accepted_correct_base_value_count,
            "false_accept_count": self.false_accept_count,
            "no_read_count": self.no_read_count,
            "exact_text_accuracy": self.exact_text_accuracy,
            "exact_base_value_accuracy": self.exact_base_value_accuracy,
            "lowest_correct_confidence": self.lowest_correct_confidence,
            "highest_incorrect_confidence": self.highest_incorrect_confidence,
            "worst_accepted_confidence": self.worst_accepted_confidence,
        }


class DigitTemplateRecognizer:
    def __init__(
        self,
        *,
        template_dir: Path | str,
        target_id: str,
        thresholds: DigitTemplateThresholds | None = None,
        normalized_height: int = 32,
        max_segment_gap_px: int = 1,
        min_characters: int = 2,
        max_characters: int = 16,
    ) -> None:
        self.template_dir = Path(template_dir)
        self.target_id = _clean_target_id(target_id)
        self.thresholds = thresholds or DigitTemplateThresholds()
        self.normalized_height = _positive_int(normalized_height, "normalized_height")
        self.max_segment_gap_px = _non_negative_int(max_segment_gap_px, "max_segment_gap_px")
        self.min_characters = _positive_int(min_characters, "min_characters")
        self.max_characters = _positive_int(max_characters, "max_characters")
        if self.min_characters > self.max_characters:
            raise DigitTemplateRecognizerError("min_characters must be less than or equal to max_characters.")
        self.library = load_digit_template_library(
            template_dir=self.template_dir,
            target_id=self.target_id,
            normalized_height=self.normalized_height,
        )

    def recognize_image(
        self,
        image: Path | str | BinaryPixels | Sequence[Sequence[int]],
        *,
        save_debug: Path | str | None = None,
    ) -> DigitTemplateRecognitionResult:
        image_path = str(image) if isinstance(image, (str, Path)) else None
        source_matrix = _load_grayscale_matrix(image)
        binary, threshold, polarity = _threshold_to_binary(source_matrix)
        segments = self._segment(binary)

        metadata: dict[str, Any] = {
            "threshold": threshold,
            "foreground_polarity": polarity,
            "segment_count": len(segments),
            "template_library": self.library.to_dict(),
            "metric_description": (
                "binary_mask_similarity compares centered, height-normalized binary glyph masks. "
                "Normal glyphs use binary intersection-over-union; narrow glyphs use Dice overlap."
            ),
        }

        if not _has_foreground(binary):
            result = self._invalid_result(
                image_path=image_path,
                failure_reason="no_foreground",
                metadata=metadata,
            )
            self._save_debug_if_requested(save_debug, source_matrix, binary, (), result)
            return result
        if len(segments) < self.min_characters:
            result = self._invalid_result(
                image_path=image_path,
                failure_reason="too_few_characters",
                metadata=metadata,
            )
            self._save_debug_if_requested(save_debug, source_matrix, binary, segments, result)
            return result
        if len(segments) > self.max_characters:
            result = self._invalid_result(
                image_path=image_path,
                failure_reason="too_many_characters",
                metadata=metadata,
            )
            self._save_debug_if_requested(save_debug, source_matrix, binary, segments, result)
            return result

        diagnostics = tuple(
            self._match_segment(index, segment)
            for index, segment in enumerate(segments, start=1)
        )
        labels = tuple(diagnostic.best_label for diagnostic in diagnostics)
        raw_recognized_text = "".join(label_to_text(label) for label in labels)
        recognized_text = _canonicalize_compact_price_separator(raw_recognized_text)
        if raw_recognized_text != recognized_text:
            metadata["raw_recognized_text"] = raw_recognized_text
            metadata["separator_normalization"] = "decimal_comma_glyph_to_period"
        accepted = all(diagnostic.accepted for diagnostic in diagnostics)
        confidence = min((diagnostic.best_score for diagnostic in diagnostics), default=0.0)

        failure_reason: str | None = None
        normalized_base_value: int | None = None
        valid = False
        if not accepted:
            failure_reason = _first_character_failure(diagnostics)
        elif not BUY_MAX_PRICE_RE.fullmatch(recognized_text):
            failure_reason = "invalid_format"
        else:
            try:
                normalized_base_value = normalize_compact_price(recognized_text)
                valid = True
            except DigitTemplateRecognizerError:
                failure_reason = "parse_failure"

        result = DigitTemplateRecognitionResult(
            target_id=self.target_id,
            image_path=image_path,
            recognized_text=recognized_text,
            normalized_base_value=normalized_base_value,
            valid=valid,
            confidence=round(confidence, 6),
            per_character=diagnostics,
            failure_reason=failure_reason,
            metadata=metadata,
        )
        self._save_debug_if_requested(save_debug, source_matrix, binary, segments, result)
        return result

    def _invalid_result(
        self,
        *,
        image_path: str | None,
        failure_reason: str,
        metadata: dict[str, Any],
    ) -> DigitTemplateRecognitionResult:
        return DigitTemplateRecognitionResult(
            target_id=self.target_id,
            image_path=image_path,
            recognized_text="",
            normalized_base_value=None,
            valid=False,
            confidence=0.0,
            failure_reason=failure_reason,
            metadata=metadata,
        )

    def _segment(self, binary: BinaryPixels) -> tuple[PreprocessedGlyph, ...]:
        width = len(binary[0])
        height = len(binary)
        foreground_columns = [
            x
            for x in range(width)
            if any(binary[y][x] for y in range(height))
        ]
        if not foreground_columns:
            return ()

        groups: list[tuple[int, int]] = []
        start = previous = foreground_columns[0]
        for column in foreground_columns[1:]:
            if column - previous <= self.max_segment_gap_px:
                previous = column
                continue
            groups.append((start, previous))
            start = previous = column
        groups.append((start, previous))

        segments: list[PreprocessedGlyph] = []
        for x_start, x_end in groups:
            rows = [
                y
                for y in range(height)
                if any(binary[y][x] for x in range(x_start, x_end + 1))
            ]
            if not rows:
                continue
            bbox = DigitBoundingBox(
                x=x_start,
                y=min(rows),
                width=x_end - x_start + 1,
                height=max(rows) - min(rows) + 1,
            )
            cropped = _crop(binary, bbox)
            normalized = _normalize_height(cropped, self.normalized_height)
            segments.append(
                PreprocessedGlyph(
                    pixels=normalized,
                    bbox=bbox,
                    threshold=0,
                    foreground_polarity="segmented",
                )
            )
        return tuple(sorted(segments, key=lambda segment: segment.bbox.x))

    def _match_segment(self, index: int, segment: PreprocessedGlyph) -> DigitCharacterDiagnostic:
        scores: list[tuple[str, float]] = []
        for label in self.library.labels:
            label_scores = [
                _binary_mask_similarity(segment.pixels, template.pixels)
                for template in self.library.templates_for_label(label)
            ]
            scores.append((label, max(label_scores)))
        scores.sort(key=lambda item: item[1], reverse=True)
        best_label, best_score = scores[0]
        second_label, second_score = scores[1]
        margin = best_score - second_score
        min_score, min_margin = self.thresholds.limits_for(best_label)
        failure_reason = None
        if best_score < min_score:
            failure_reason = "low_score"
        elif margin < min_margin:
            failure_reason = "ambiguous"
        return DigitCharacterDiagnostic(
            index=index,
            best_label=best_label,
            best_score=round(best_score, 6),
            second_label=second_label,
            second_score=round(second_score, 6),
            margin=round(margin, 6),
            bbox=segment.bbox,
            accepted=failure_reason is None,
            min_score=min_score,
            min_margin=min_margin,
            failure_reason=failure_reason,
        )

    def _save_debug_if_requested(
        self,
        save_debug: Path | str | None,
        source_matrix: tuple[tuple[int, ...], ...],
        binary: BinaryPixels,
        segments: tuple[PreprocessedGlyph, ...],
        result: DigitTemplateRecognitionResult,
    ) -> None:
        if save_debug is None:
            return
        debug_dir = resolve_safe_output_path(Path(save_debug))
        debug_dir.mkdir(parents=True, exist_ok=True)
        _save_binary_png(debug_dir / "thresholded_input.png", binary)
        _save_segmentation_overlay(debug_dir / "segmentation_overlay.png", source_matrix, segments)
        for index, segment in enumerate(segments, start=1):
            _save_binary_png(debug_dir / f"char_{index:02d}.png", segment.pixels)
        (debug_dir / "diagnostics.json").write_text(
            json.dumps(result.to_dict(), indent=2, sort_keys=True),
            encoding="utf-8",
        )


def load_digit_template_library(
    *,
    template_dir: Path | str,
    target_id: str,
    normalized_height: int = 32,
) -> DigitTemplateLibrary:
    root = Path(template_dir)
    clean_target = _clean_target_id(target_id)
    target_dir = root / clean_target
    if not target_dir.exists() or not target_dir.is_dir():
        raise DigitTemplateRecognizerError(f"Digit-template target directory does not exist: {target_dir}.")

    templates: list[DigitTemplateImage] = []
    missing_folders: list[str] = []
    missing_images: list[str] = []
    for label in REQUIRED_DIGIT_TEMPLATE_LABELS + OPTIONAL_DIGIT_TEMPLATE_LABELS:
        label_dir = target_dir / label
        if not label_dir.exists() or not label_dir.is_dir():
            if label in REQUIRED_DIGIT_TEMPLATE_LABELS:
                missing_folders.append(label)
            continue
        image_paths = tuple(sorted(label_dir.glob("*.png")))
        if not image_paths:
            if label in REQUIRED_DIGIT_TEMPLATE_LABELS:
                missing_images.append(label)
            continue
        for image_path in image_paths:
            glyph = _preprocess_glyph_image(image_path, normalized_height=normalized_height)
            templates.append(
                DigitTemplateImage(
                    label=label,
                    width=glyph.width,
                    height=glyph.height,
                    pixels=glyph.pixels,
                    source_path=str(image_path),
                )
            )

    if missing_folders:
        raise DigitTemplateRecognizerError(
            f"Missing required label folders: {', '.join(missing_folders)}."
        )
    if missing_images:
        raise DigitTemplateRecognizerError(
            f"Missing PNG templates for labels: {', '.join(missing_images)}."
        )
    return DigitTemplateLibrary(
        template_dir=str(root),
        target_id=clean_target,
        templates=tuple(templates),
    )


def normalize_compact_price(text: str) -> int:
    if not BUY_MAX_PRICE_RE.fullmatch(text):
        raise DigitTemplateRecognizerError(f"Invalid buy.max_price text format: {text!r}.")
    if not any(char in "123456789" for char in text[:-1]):
        raise DigitTemplateRecognizerError("Compact price must be positive.")
    try:
        value = PriceParser().parse(text)
    except PriceParseError as exc:
        raise DigitTemplateRecognizerError(f"Could not normalize buy.max_price: {text!r}.") from exc
    return value


def normalize_b_suffix_price(text: str) -> int:
    """Backward-compatible name for callers that predate compact M/B prices."""
    return normalize_compact_price(text)


def _canonicalize_compact_price_separator(text: str) -> str:
    match = re.fullmatch(r"(?P<whole>\d{1,3}),(?P<fraction>\d{1,2})(?P<unit>[BM])", text)
    if match is None:
        return text
    return f"{match.group('whole')}.{match.group('fraction')}{match.group('unit')}"


def load_benchmark_labels(labels_csv: Path | str, *, target_id: str) -> tuple[BenchmarkLabel, ...]:
    clean_target = _clean_target_id(target_id)
    path = Path(labels_csv)
    if not path.exists() or not path.is_file():
        raise DigitTemplateRecognizerError(f"Benchmark labels CSV does not exist: {path}.")
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        required_columns = {"file", "target_id", "expected_text", "expected_base_value"}
        if set(reader.fieldnames or ()) != required_columns:
            raise DigitTemplateRecognizerError(
                "labels.csv must contain file,target_id,expected_text,expected_base_value columns."
            )
        labels: list[BenchmarkLabel] = []
        for row_number, row in enumerate(reader, start=2):
            if row["target_id"] != clean_target:
                raise DigitTemplateRecognizerError(
                    f"Row {row_number} target_id {row['target_id']!r} does not match {clean_target!r}."
                )
            expected_text = row["expected_text"].strip()
            expected_base_raw = row["expected_base_value"].strip()
            if not expected_base_raw.isdigit():
                raise DigitTemplateRecognizerError(f"Row {row_number} expected_base_value must be an integer.")
            labels.append(
                BenchmarkLabel(
                    file=row["file"].strip(),
                    target_id=row["target_id"].strip(),
                    expected_text=expected_text,
                    expected_base_value=int(expected_base_raw),
                )
            )
    return tuple(labels)


def run_digit_template_benchmark(
    *,
    recognizer: DigitTemplateRecognizer,
    validation_dir: Path | str,
    labels_csv: Path | str,
    labels_target_id: str | None = None,
    save_debug_failures: Path | str | None = None,
) -> DigitTemplateBenchmarkReport:
    validation_root = Path(validation_dir)
    image_dir = validation_root / "images"
    if not image_dir.exists() or not image_dir.is_dir():
        raise DigitTemplateRecognizerError(f"Validation images directory does not exist: {image_dir}.")
    labels = load_benchmark_labels(
        labels_csv,
        target_id=labels_target_id or recognizer.target_id,
    )

    latencies: list[float] = []
    result_rows: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    confusion: dict[str, dict[str, int]] = {}
    exact_text_matches = 0
    exact_base_value_matches = 0
    false_accept_count = 0
    no_read_count = 0
    ambiguous_count = 0
    invalid_format_count = 0
    parse_failure_count = 0

    for label in labels:
        image_path = image_dir / label.file
        debug_dir = None
        started = perf_counter()
        result = recognizer.recognize_image(image_path)
        elapsed_ms = (perf_counter() - started) * 1000.0
        latencies.append(elapsed_ms)

        text_match = result.recognized_text == label.expected_text
        base_match = result.normalized_base_value == label.expected_base_value
        if text_match:
            exact_text_matches += 1
        if base_match:
            exact_base_value_matches += 1
        false_accept = result.valid and not base_match
        if false_accept:
            false_accept_count += 1
        if not result.valid:
            no_read_count += 1
            if result.failure_reason == "ambiguous":
                ambiguous_count += 1
            elif result.failure_reason == "invalid_format":
                invalid_format_count += 1
            elif result.failure_reason == "parse_failure":
                parse_failure_count += 1

        _update_confusion(confusion, label.expected_text, result.recognized_text)

        if (false_accept or not result.valid) and save_debug_failures is not None:
            debug_dir = resolve_safe_output_path(Path(save_debug_failures)) / Path(label.file).stem
            result = recognizer.recognize_image(image_path, save_debug=debug_dir)

        row = {
            "file": label.file,
            "expected_text": label.expected_text,
            "expected_base_value": label.expected_base_value,
            "recognized_text": result.recognized_text,
            "normalized_base_value": result.normalized_base_value,
            "valid": result.valid,
            "confidence": result.confidence,
            "failure_reason": result.failure_reason,
            "latency_ms": round(elapsed_ms, 3),
            "text_match": text_match,
            "base_value_match": base_match,
            "false_accept": false_accept,
            "debug_dir": str(debug_dir) if debug_dir else None,
        }
        result_rows.append(row)
        if false_accept or not result.valid:
            failures.append(row)

    total = len(labels)
    return DigitTemplateBenchmarkReport(
        total_images=total,
        exact_text_matches=exact_text_matches,
        exact_base_value_matches=exact_base_value_matches,
        exact_text_accuracy=_accuracy(exact_text_matches, total),
        exact_base_value_accuracy=_accuracy(exact_base_value_matches, total),
        false_accept_count=false_accept_count,
        no_read_count=no_read_count,
        ambiguous_count=ambiguous_count,
        invalid_format_count=invalid_format_count,
        parse_failure_count=parse_failure_count,
        average_latency_ms=round(sum(latencies) / total, 3) if total else 0.0,
        p95_latency_ms=round(_p95(latencies), 3),
        per_label_confusion=confusion,
        failure_examples=tuple(failures[:10]),
        results=tuple(result_rows),
    )


def summarize_threshold_benchmark(
    report: DigitTemplateBenchmarkReport,
    *,
    threshold: float,
) -> DigitTemplateThresholdSweepSummary:
    if threshold < 0.0 or threshold > 1.0:
        raise DigitTemplateRecognizerError("threshold must be between 0.0 and 1.0.")
    accepted_rows = [row for row in report.results if row.get("valid") is True]
    correct_confidences = [
        float(row["confidence"])
        for row in report.results
        if row.get("text_match") is True and isinstance(row.get("confidence"), (int, float))
    ]
    incorrect_confidences = [
        float(row["confidence"])
        for row in report.results
        if row.get("text_match") is not True and isinstance(row.get("confidence"), (int, float))
    ]
    accepted_confidences = [
        float(row["confidence"])
        for row in accepted_rows
        if isinstance(row.get("confidence"), (int, float))
    ]
    return DigitTemplateThresholdSweepSummary(
        threshold=round(threshold, 6),
        accepted_count=len(accepted_rows),
        accepted_correct_text_count=sum(1 for row in accepted_rows if row.get("text_match") is True),
        accepted_correct_base_value_count=sum(1 for row in accepted_rows if row.get("base_value_match") is True),
        false_accept_count=report.false_accept_count,
        no_read_count=report.no_read_count,
        exact_text_accuracy=report.exact_text_accuracy,
        exact_base_value_accuracy=report.exact_base_value_accuracy,
        lowest_correct_confidence=round(min(correct_confidences), 6) if correct_confidences else None,
        highest_incorrect_confidence=round(max(incorrect_confidences), 6) if incorrect_confidences else None,
        worst_accepted_confidence=round(min(accepted_confidences), 6) if accepted_confidences else None,
    )


def run_digit_template_threshold_sweep(
    *,
    template_dir: Path | str,
    target_id: str,
    validation_dir: Path | str,
    labels_csv: Path | str,
    thresholds: Sequence[float],
    labels_target_id: str | None = None,
    min_margin: float = 0.06,
    strict_min_margin: float = 0.08,
) -> tuple[DigitTemplateThresholdSweepSummary, ...]:
    summaries: list[DigitTemplateThresholdSweepSummary] = []
    for threshold in thresholds:
        recognizer = DigitTemplateRecognizer(
            template_dir=template_dir,
            target_id=target_id,
            thresholds=DigitTemplateThresholds(
                min_score=threshold,
                min_margin=min_margin,
                strict_min_score=threshold,
                strict_min_margin=strict_min_margin,
            ),
        )
        report = run_digit_template_benchmark(
            recognizer=recognizer,
            validation_dir=validation_dir,
            labels_csv=labels_csv,
            labels_target_id=labels_target_id,
        )
        summaries.append(summarize_threshold_benchmark(report, threshold=threshold))
    return tuple(summaries)


def resolve_safe_output_path(path: Path) -> Path:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    root = Path.cwd().resolve()
    resolved = candidate.resolve()
    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise DigitTemplateRecognizerError("Debug/output path must be project-local.") from exc
    blocked = set(part.lower() for part in relative.parts).intersection(_PROTECTED_OUTPUT_PARTS)
    if blocked:
        raise DigitTemplateRecognizerError(
            f"Debug/output path must not target protected directories: {', '.join(sorted(blocked))}."
        )
    return resolved


def _preprocess_glyph_image(path: Path, *, normalized_height: int) -> PreprocessedGlyph:
    matrix = _load_grayscale_matrix(path)
    binary, threshold, polarity = _threshold_to_binary(matrix)
    bbox = _foreground_bbox(binary)
    if bbox is None:
        raise DigitTemplateRecognizerError(f"Template image has no foreground: {path}.")
    cropped = _crop(binary, bbox)
    normalized = _normalize_height(cropped, normalized_height)
    return PreprocessedGlyph(
        pixels=normalized,
        bbox=bbox,
        threshold=threshold,
        foreground_polarity=polarity,
    )


def _load_grayscale_matrix(image: Path | str | BinaryPixels | Sequence[Sequence[int]]) -> tuple[tuple[int, ...], ...]:
    if isinstance(image, (str, Path)):
        return _load_grayscale_from_path(Path(image))
    rows: list[tuple[int, ...]] = []
    width: int | None = None
    for row in image:
        clean_row = tuple(_pixel_to_gray(pixel) for pixel in row)
        if width is None:
            width = len(clean_row)
        elif len(clean_row) != width:
            raise DigitTemplateRecognizerError("Input image rows must have equal width.")
        rows.append(clean_row)
    if not rows or not rows[0]:
        raise DigitTemplateRecognizerError("Input image cannot be empty.")
    return tuple(rows)


def _load_grayscale_from_path(path: Path) -> tuple[tuple[int, ...], ...]:
    if not path.exists() or not path.is_file():
        raise DigitTemplateRecognizerError(f"Image file does not exist: {path}.")
    if path.stat().st_size <= 0:
        raise DigitTemplateRecognizerError(f"Image file is empty: {path}.")
    try:
        image_module = importlib.import_module("PIL.Image")
        with image_module.open(path) as image:
            grayscale = image.convert("L")
            width, height = grayscale.size
            data = list(grayscale.getdata())
    except ModuleNotFoundError:
        try:
            cv2 = importlib.import_module("cv2")
        except ModuleNotFoundError as exc:
            raise DigitTemplateRecognizerError("Install Pillow or OpenCV to load PNG images.") from exc
        loaded = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if loaded is None:
            raise DigitTemplateRecognizerError(f"Image file is not a supported PNG: {path}.")
        height, width = loaded.shape[:2]
        data = [int(value) for row in loaded.tolist() for value in row]
    return tuple(
        tuple(int(data[(y * width) + x]) for x in range(width))
        for y in range(height)
    )


def _threshold_to_binary(matrix: tuple[tuple[int, ...], ...]) -> tuple[BinaryPixels, int, str]:
    flat = [pixel for row in matrix for pixel in row]
    threshold = _otsu_threshold(flat)
    dark = sum(1 for value in flat if value <= threshold)
    light = len(flat) - dark
    use_dark = dark <= light
    rows = tuple(
        tuple(1 if ((value <= threshold) if use_dark else (value > threshold)) else 0 for value in row)
        for row in matrix
    )
    return rows, threshold, "dark" if use_dark else "light"


def _otsu_threshold(values: Sequence[int]) -> int:
    histogram = [0] * 256
    for value in values:
        histogram[value] += 1
    total = len(values)
    total_sum = sum(index * count for index, count in enumerate(histogram))
    background_sum = 0
    background_weight = 0
    best_variance = -1.0
    threshold = 0
    for index, count in enumerate(histogram):
        background_weight += count
        background_sum += index * count
        foreground_weight = total - background_weight
        if background_weight == 0 or foreground_weight == 0:
            continue
        background_mean = background_sum / background_weight
        foreground_mean = (total_sum - background_sum) / foreground_weight
        variance = background_weight * foreground_weight * (background_mean - foreground_mean) ** 2
        if variance > best_variance:
            best_variance = variance
            threshold = index
    return threshold


def _foreground_bbox(binary: BinaryPixels) -> DigitBoundingBox | None:
    points = [
        (x, y)
        for y, row in enumerate(binary)
        for x, pixel in enumerate(row)
        if pixel
    ]
    if not points:
        return None
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return DigitBoundingBox(
        x=min(xs),
        y=min(ys),
        width=max(xs) - min(xs) + 1,
        height=max(ys) - min(ys) + 1,
    )


def _crop(binary: BinaryPixels, bbox: DigitBoundingBox) -> BinaryPixels:
    return tuple(
        tuple(binary[y][bbox.x : bbox.x + bbox.width])
        for y in range(bbox.y, bbox.y + bbox.height)
    )


def _normalize_height(binary: BinaryPixels, normalized_height: int) -> BinaryPixels:
    source_height = len(binary)
    source_width = len(binary[0])
    target_width = max(1, round(source_width * normalized_height / source_height))
    return tuple(
        tuple(
            binary[min(source_height - 1, int(y * source_height / normalized_height))][
                min(source_width - 1, int(x * source_width / target_width))
            ]
            for x in range(target_width)
        )
        for y in range(normalized_height)
    )


def _binary_mask_similarity(left: BinaryPixels, right: BinaryPixels) -> float:
    width = max(len(left[0]), len(right[0])) + 4
    height = max(len(left), len(right)) + 4
    left_canvas = _center_on_canvas(left, width=width, height=height)
    best_score = 0.0
    use_thin_glyph_score = min(len(left[0]), len(right[0])) <= 9
    x_shifts = range(-1, 2) if use_thin_glyph_score else range(0, 1)
    y_shifts = range(-1, 2) if use_thin_glyph_score else range(0, 1)
    for x_shift in x_shifts:
        for y_shift in y_shifts:
            right_canvas = _center_on_canvas(
                right,
                width=width,
                height=height,
                x_shift=x_shift,
                y_shift=y_shift,
            )
            if use_thin_glyph_score:
                score = _flat_binary_dice_overlap(left_canvas, right_canvas)
            else:
                score = _flat_binary_iou(left_canvas, right_canvas)
            best_score = max(best_score, score)
    return best_score


def _flat_binary_iou(left_canvas: tuple[int, ...], right_canvas: tuple[int, ...]) -> float:
    intersection = 0
    union = 0
    for left_pixel, right_pixel in zip(left_canvas, right_canvas):
        if left_pixel or right_pixel:
            union += 1
            if left_pixel and right_pixel:
                intersection += 1
    return intersection / union if union else 0.0


def _flat_binary_dice_overlap(left_canvas: tuple[int, ...], right_canvas: tuple[int, ...]) -> float:
    intersection = 0
    left_count = 0
    right_count = 0
    for left_pixel, right_pixel in zip(left_canvas, right_canvas):
        if left_pixel:
            left_count += 1
        if right_pixel:
            right_count += 1
        if left_pixel and right_pixel:
            intersection += 1
    total = left_count + right_count
    return (2 * intersection / total) if total else 0.0


def _center_on_canvas(
    binary: BinaryPixels,
    *,
    width: int,
    height: int,
    x_shift: int = 0,
    y_shift: int = 0,
) -> tuple[int, ...]:
    source_width = len(binary[0])
    source_height = len(binary)
    x_offset = (width - source_width) // 2 + x_shift
    y_offset = (height - source_height) // 2 + y_shift
    canvas = [0] * (width * height)
    for y, row in enumerate(binary):
        for x, pixel in enumerate(row):
            canvas_x = x_offset + x
            canvas_y = y_offset + y
            if pixel and 0 <= canvas_x < width and 0 <= canvas_y < height:
                canvas[canvas_y * width + canvas_x] = 1
    return tuple(canvas)


def _has_foreground(binary: BinaryPixels) -> bool:
    return any(pixel for row in binary for pixel in row)


def _first_character_failure(diagnostics: tuple[DigitCharacterDiagnostic, ...]) -> str:
    for diagnostic in diagnostics:
        if diagnostic.failure_reason:
            return diagnostic.failure_reason
    return "character_rejected"


def _save_binary_png(path: Path, binary: BinaryPixels) -> None:
    image_module = importlib.import_module("PIL.Image")
    path.parent.mkdir(parents=True, exist_ok=True)
    width = len(binary[0])
    height = len(binary)
    image = image_module.new("L", (width, height))
    image.putdata([0 if pixel else 255 for row in binary for pixel in row])
    image.save(path)


def _save_segmentation_overlay(
    path: Path,
    matrix: tuple[tuple[int, ...], ...],
    segments: tuple[PreprocessedGlyph, ...],
) -> None:
    image_module = importlib.import_module("PIL.Image")
    draw_module = importlib.import_module("PIL.ImageDraw")
    width = len(matrix[0])
    height = len(matrix)
    image = image_module.new("RGB", (width, height))
    image.putdata([(pixel, pixel, pixel) for row in matrix for pixel in row])
    draw = draw_module.Draw(image)
    for segment in segments:
        bbox = segment.bbox
        draw.rectangle(
            (bbox.x, bbox.y, bbox.x + bbox.width - 1, bbox.y + bbox.height - 1),
            outline=(255, 0, 0),
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)


def _pixel_to_gray(pixel: object) -> int:
    if not isinstance(pixel, int) or isinstance(pixel, bool) or not 0 <= pixel <= 255:
        raise DigitTemplateRecognizerError("Input image pixels must be integers from 0 to 255.")
    return pixel


def _positive_int(value: int, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise DigitTemplateRecognizerError(f"{name} must be a positive integer.")
    return value


def _non_negative_int(value: int, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise DigitTemplateRecognizerError(f"{name} must be a non-negative integer.")
    return value


def _clean_target_id(target_id: str) -> str:
    if not isinstance(target_id, str) or not target_id.strip():
        raise DigitTemplateRecognizerError("target_id must be a non-empty string.")
    return target_id.strip()


def _accuracy(matches: int, total: int) -> float:
    return round(matches / total, 6) if total else 0.0


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    sorted_values = sorted(values)
    index = min(len(sorted_values) - 1, int(round((len(sorted_values) - 1) * 0.95)))
    return sorted_values[index]


def _update_confusion(confusion: dict[str, dict[str, int]], expected_text: str, actual_text: str) -> None:
    expected = text_to_labels(expected_text)
    actual = text_to_labels(actual_text)
    max_length = max(len(expected), len(actual))
    for index in range(max_length):
        expected_label = expected[index] if index < len(expected) else "<missing_expected>"
        actual_label = actual[index] if index < len(actual) else "<missing_actual>"
        confusion.setdefault(expected_label, {})
        confusion[expected_label][actual_label] = confusion[expected_label].get(actual_label, 0) + 1
