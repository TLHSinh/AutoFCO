from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
import json
from pathlib import Path
from time import perf_counter
from typing import Any, Protocol, TextIO

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.ocr.digit_template_models import (
    DigitTemplateRecognitionResult,
    DigitTemplateRecognizerError,
    DigitTemplateThresholds,
)
from fc_auto.ocr.digit_template_recognizer import DigitTemplateRecognizer, resolve_safe_output_path
from fc_auto.workflow.live_buy_models import LiveBuyWorkflowError, LivePriceRead


BUY_MAX_PRICE_TARGET_ID = "buy.max_price"
DEFAULT_DIGIT_TEMPLATE_DIR = Path("configs/ocr_digit_templates/fc_online_1920x1080_physical/v1")
DEFAULT_DIGIT_TEMPLATE_SHADOW_LOG = Path("exports/logs/digit_template_shadow_buy_max_price.jsonl")
DEFAULT_DIGIT_TEMPLATE_DEBUG_FAILURES_DIR = Path("exports/diagnostics/digit_template_shadow_failures")


class DigitTemplateRecognizerLike(Protocol):
    def recognize_image(
        self,
        image: Any,
        *,
        save_debug: Path | str | None = None,
    ) -> DigitTemplateRecognitionResult:
        ...


RecognizerFactory = Callable[..., DigitTemplateRecognizerLike]


@dataclass(frozen=True, slots=True)
class DigitTemplateShadowConfig:
    enabled: bool = False
    write_log: bool = True
    template_dir: Path = DEFAULT_DIGIT_TEMPLATE_DIR
    target_id: str = BUY_MAX_PRICE_TARGET_ID
    template_target_id: str | None = None
    min_score: float = 0.88
    min_margin: float = 0.06
    strict_min_score: float = 0.92
    strict_min_margin: float = 0.08
    log_file: Path | None = None
    save_debug_failures: bool = False
    debug_failures_dir: Path = DEFAULT_DIGIT_TEMPLATE_DEBUG_FAILURES_DIR

    @property
    def thresholds(self) -> DigitTemplateThresholds:
        return DigitTemplateThresholds(
            min_score=self.min_score,
            min_margin=self.min_margin,
            strict_min_score=self.strict_min_score,
            strict_min_margin=self.strict_min_margin,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "write_log": self.write_log,
            "template_dir": str(self.template_dir),
            "target_id": self.target_id,
            "template_target_id": self.template_target_id or self.target_id,
            "min_score": self.min_score,
            "min_margin": self.min_margin,
            "strict_min_score": self.strict_min_score,
            "strict_min_margin": self.strict_min_margin,
            "log_file": str(self.log_file) if self.log_file is not None else None,
            "save_debug_failures": self.save_debug_failures,
            "debug_failures_dir": str(self.debug_failures_dir),
        }


@dataclass(frozen=True, slots=True)
class DigitTemplateShadowRead:
    target_id: str
    run_id: str
    iteration: int
    phase: str
    timestamp: datetime
    monotonic_timestamp: float
    source_ocr_text: str | None
    source_ocr_base_value: int | None
    source_ocr_valid: bool
    digit_template_text: str | None
    digit_template_base_value: int | None
    digit_template_valid: bool
    digit_template_failure_reason: str | None
    digit_template_confidence: float | None
    digit_template_latency_ms: float | None
    agreement: bool
    conflict: bool
    no_read: bool
    image_path: str | None = None
    debug_path: str | None = None
    fresh_capture_timestamp: str | None = None
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "run_id": self.run_id,
            "iteration": self.iteration,
            "phase": self.phase,
            "timestamp": self.timestamp.isoformat(),
            "monotonic_timestamp": self.monotonic_timestamp,
            "source_ocr_text": self.source_ocr_text,
            "source_ocr_base_value": self.source_ocr_base_value,
            "source_ocr_valid": self.source_ocr_valid,
            "digit_template_text": self.digit_template_text,
            "digit_template_base_value": self.digit_template_base_value,
            "digit_template_valid": self.digit_template_valid,
            "digit_template_failure_reason": self.digit_template_failure_reason,
            "digit_template_confidence": self.digit_template_confidence,
            "digit_template_latency_ms": self.digit_template_latency_ms,
            "agreement": self.agreement,
            "conflict": self.conflict,
            "no_read": self.no_read,
            "image_path": self.image_path,
            "debug_path": self.debug_path,
            "fresh_capture_timestamp": self.fresh_capture_timestamp,
            "error": self.error,
            "metadata": dict(self.metadata),
        }


class DigitTemplateShadowService:
    """Runs digit-template OCR for BUY max-price shadow or non-submit decision reads."""

    def __init__(
        self,
        config: DigitTemplateShadowConfig,
        *,
        run_id: str,
        clock: Callable[[], datetime],
        monotonic: Callable[[], float],
        recognizer_factory: RecognizerFactory = DigitTemplateRecognizer,
    ) -> None:
        self.config = config
        self.run_id = run_id
        self.clock = clock
        self.monotonic = monotonic
        self.records: list[DigitTemplateShadowRead] = []
        self.actual_log_path: Path | None = None
        self._handle: TextIO | None = None
        self._recognizer: DigitTemplateRecognizerLike | None = None
        if not self.config.enabled:
            return
        try:
            self._recognizer = recognizer_factory(
                template_dir=self.config.template_dir,
                target_id=self.config.template_target_id or self.config.target_id,
                thresholds=self.config.thresholds,
            )
        except DigitTemplateRecognizerError as exc:
            raise LiveBuyWorkflowError(f"Digit-template shadow initialization failed: {exc}") from exc
        except Exception as exc:
            raise LiveBuyWorkflowError(f"Digit-template shadow initialization failed: {exc}") from exc

        if self.config.write_log:
            log_file = self.config.log_file or DEFAULT_DIGIT_TEMPLATE_SHADOW_LOG
            self.actual_log_path = _resolve_shadow_log_path(log_file, run_id=run_id)
            self.actual_log_path.parent.mkdir(parents=True, exist_ok=True)
            self._handle = self.actual_log_path.open("w", encoding="utf-8")

    @property
    def enabled(self) -> bool:
        return self.config.enabled

    def close(self) -> None:
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    def record_read(
        self,
        source_read: LivePriceRead,
        *,
        iteration: int,
        phase: str,
        fresh_capture_timestamp: str | None = None,
    ) -> DigitTemplateShadowRead | None:
        if not self.enabled:
            return None
        if source_read.target_id != self.config.target_id:
            return None
        if self._recognizer is None:
            return self._error_read(
                source_read,
                iteration=iteration,
                phase=phase,
                fresh_capture_timestamp=fresh_capture_timestamp,
                error="digit_template_recognizer_not_initialized",
            )

        image_input = _image_input_from_price_read(source_read)
        if image_input is None:
            return self._error_read(
                source_read,
                iteration=iteration,
                phase=phase,
                fresh_capture_timestamp=fresh_capture_timestamp,
                error="digit_template_crop_unavailable",
            )

        try:
            result, latency_ms, debug_path = self._recognize_image_input(
                image_input,
                iteration=iteration,
                phase=phase,
            )
        except Exception as exc:
            return self._error_read(
                source_read,
                iteration=iteration,
                phase=phase,
                fresh_capture_timestamp=fresh_capture_timestamp,
                error=str(exc),
            )

        source_valid = source_read.base_value > 0
        digit_valid = result.valid and result.normalized_base_value is not None
        agreement = bool(source_valid and digit_valid and result.normalized_base_value == source_read.base_value)
        conflict = bool(source_valid and digit_valid and result.normalized_base_value != source_read.base_value)
        read = DigitTemplateShadowRead(
            target_id=source_read.target_id,
            run_id=self.run_id,
            iteration=iteration,
            phase=phase,
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            source_ocr_text=source_read.raw_text,
            source_ocr_base_value=source_read.base_value,
            source_ocr_valid=source_valid,
            digit_template_text=result.recognized_text,
            digit_template_base_value=result.normalized_base_value,
            digit_template_valid=digit_valid,
            digit_template_failure_reason=result.failure_reason,
            digit_template_confidence=result.confidence,
            digit_template_latency_ms=latency_ms,
            agreement=agreement,
            conflict=conflict,
            no_read=not digit_valid,
            image_path=result.image_path,
            debug_path=str(debug_path) if debug_path is not None else None,
            fresh_capture_timestamp=fresh_capture_timestamp,
            metadata={"recognition": result.to_dict()},
        )
        self._store(read)
        return read

    def record_decision_read(
        self,
        image: Any,
        *,
        iteration: int,
        phase: str,
        fresh_capture_timestamp: str | None = None,
        source_read: LivePriceRead | None = None,
    ) -> tuple[LivePriceRead | None, DigitTemplateShadowRead]:
        image_input = _image_frame_to_grayscale_matrix(image) if isinstance(image, ImageFrame) else image
        if not self.enabled or self._recognizer is None:
            placeholder = source_read or _placeholder_source_read()
            read = self._error_read(
                placeholder,
                iteration=iteration,
                phase=phase,
                fresh_capture_timestamp=fresh_capture_timestamp,
                error="digit_template_recognizer_not_initialized",
            )
            return (None, read)
        try:
            result, latency_ms, debug_path = self._recognize_image_input(
                image_input,
                iteration=iteration,
                phase=phase,
            )
        except Exception as exc:
            placeholder = source_read or _placeholder_source_read()
            read = self._error_read(
                placeholder,
                iteration=iteration,
                phase=phase,
                fresh_capture_timestamp=fresh_capture_timestamp,
                error=str(exc),
            )
            return (None, read)

        source_valid = source_read is not None and source_read.base_value > 0
        digit_valid = result.valid and result.normalized_base_value is not None
        agreement = bool(
            source_valid
            and digit_valid
            and source_read is not None
            and result.normalized_base_value == source_read.base_value
        )
        conflict = bool(
            source_valid
            and digit_valid
            and source_read is not None
            and result.normalized_base_value != source_read.base_value
        )
        read = DigitTemplateShadowRead(
            target_id=self.config.target_id,
            run_id=self.run_id,
            iteration=iteration,
            phase=phase,
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            source_ocr_text=source_read.raw_text if source_read is not None else None,
            source_ocr_base_value=source_read.base_value if source_read is not None else None,
            source_ocr_valid=source_valid,
            digit_template_text=result.recognized_text,
            digit_template_base_value=result.normalized_base_value,
            digit_template_valid=digit_valid,
            digit_template_failure_reason=result.failure_reason,
            digit_template_confidence=result.confidence,
            digit_template_latency_ms=latency_ms,
            agreement=agreement,
            conflict=conflict,
            no_read=not digit_valid,
            image_path=result.image_path,
            debug_path=str(debug_path) if debug_path is not None else None,
            fresh_capture_timestamp=fresh_capture_timestamp,
            metadata={"recognition": result.to_dict(), "max_price_ocr_source": "digit-template"},
        )
        self._store(read)
        if not digit_valid or result.normalized_base_value is None:
            return (None, read)
        price = LivePriceRead(
            target_id=self.config.target_id,
            raw_text=result.recognized_text,
            base_value=result.normalized_base_value,
            parsed_type="price_b_suffix",
            b_value=result.normalized_base_value // 1_000_000_000,
            confidence=result.confidence,
            preprocess_mode="digit_template",
            tesseract_config_id="digit_template",
            parse_source="digit_template",
            metadata={
                "max_price_ocr_source": "digit-template",
                "decision_text": result.recognized_text,
                "decision_base_value": result.normalized_base_value,
                "decision_valid": True,
                "decision_failure_reason": None,
                "digit_template_text": result.recognized_text,
                "digit_template_base_value": result.normalized_base_value,
                "digit_template_valid": True,
                "digit_template_confidence": result.confidence,
                "digit_template_latency_ms": latency_ms,
                "source_ocr_text": source_read.raw_text if source_read is not None else None,
                "source_ocr_base_value": source_read.base_value if source_read is not None else None,
                "source_digit_agreement": agreement if source_read is not None else None,
                "fresh_capture_timestamp": fresh_capture_timestamp,
                "recognition": result.to_dict(),
            },
            crop_frame=image if isinstance(image, ImageFrame) else None,
        )
        return (price, read)

    def _recognize_image_input(
        self,
        image: Any,
        *,
        iteration: int,
        phase: str,
    ) -> tuple[DigitTemplateRecognitionResult, float, Path | None]:
        if self._recognizer is None:
            raise LiveBuyWorkflowError("Digit-template recognizer is not initialized.")
        debug_path: Path | None = None
        started = perf_counter()
        result = self._recognizer.recognize_image(image)
        latency_ms = round((perf_counter() - started) * 1000, 3)
        if not result.valid and self.config.save_debug_failures:
            debug_path = _debug_failure_path(
                self.config.debug_failures_dir,
                run_id=self.run_id,
                phase=phase,
                iteration=iteration,
            )
            result = self._recognizer.recognize_image(image, save_debug=debug_path)
        return result, latency_ms, debug_path

    def _error_read(
        self,
        source_read: LivePriceRead,
        *,
        iteration: int,
        phase: str,
        fresh_capture_timestamp: str | None,
        error: str,
    ) -> DigitTemplateShadowRead:
        read = DigitTemplateShadowRead(
            target_id=source_read.target_id,
            run_id=self.run_id,
            iteration=iteration,
            phase=phase,
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            source_ocr_text=source_read.raw_text,
            source_ocr_base_value=source_read.base_value,
            source_ocr_valid=source_read.base_value > 0 and not source_read.metadata.get("placeholder"),
            digit_template_text=None,
            digit_template_base_value=None,
            digit_template_valid=False,
            digit_template_failure_reason="error",
            digit_template_confidence=None,
            digit_template_latency_ms=None,
            agreement=False,
            conflict=False,
            no_read=True,
            fresh_capture_timestamp=fresh_capture_timestamp,
            error=error,
        )
        self._store(read)
        return read

    def _store(self, read: DigitTemplateShadowRead) -> None:
        self.records.append(read)
        if self._handle is not None:
            try:
                self._handle.write(json.dumps(read.to_dict(), sort_keys=True) + "\n")
                self._handle.flush()
            except OSError:
                return


def _resolve_shadow_log_path(path: Path, *, run_id: str) -> Path:
    resolved = resolve_safe_output_path(path)
    if not resolved.exists():
        return resolved
    return resolved.with_name(f"{resolved.stem}_{run_id}{resolved.suffix}")


def _debug_failure_path(base_dir: Path, *, run_id: str, phase: str, iteration: int) -> Path:
    safe_base = resolve_safe_output_path(base_dir)
    safe_phase = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in phase)
    return safe_base / run_id / f"{safe_phase}_{iteration:04d}"


def _image_input_from_price_read(read: LivePriceRead) -> Any | None:
    if isinstance(read.crop_frame, ImageFrame):
        return _image_frame_to_grayscale_matrix(read.crop_frame)
    if read.crop_frame is not None:
        return read.crop_frame
    crop_path = _first_string(
        read.metadata.get("crop_saved_path"),
        read.metadata.get("crop_path"),
        read.metadata.get("image_path"),
    )
    if crop_path:
        return Path(crop_path)
    nested = read.metadata.get("metadata")
    if isinstance(nested, dict):
        crop_path = _first_string(
            nested.get("crop_saved_path"),
            nested.get("crop_path"),
            nested.get("image_path"),
        )
        if crop_path:
            return Path(crop_path)
    return None


def _first_string(*values: object) -> str | None:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value
    return None


def _placeholder_source_read() -> LivePriceRead:
    return LivePriceRead(
        target_id=BUY_MAX_PRICE_TARGET_ID,
        raw_text="<digit-template-unreadable>",
        base_value=1,
        parsed_type="placeholder",
        metadata={"placeholder": True},
    )


def _image_frame_to_grayscale_matrix(frame: ImageFrame) -> tuple[tuple[int, ...], ...]:
    pixel_format = frame.pixel_format.upper()
    channels = _channel_count(pixel_format)
    expected = frame.width * frame.height * channels
    if len(frame.data) != expected:
        raise LiveBuyWorkflowError("Digit-template crop data length does not match its dimensions.")

    rows: list[tuple[int, ...]] = []
    stride = frame.width * channels
    for y in range(frame.height):
        source_row = frame.data[y * stride : (y + 1) * stride]
        row: list[int] = []
        for index in range(0, len(source_row), channels):
            if pixel_format in {"GRAY", "GREY", "L"}:
                row.append(source_row[index])
            elif pixel_format == "BGRA":
                b, g, r = source_row[index], source_row[index + 1], source_row[index + 2]
                row.append(_luminance(r, g, b))
            elif pixel_format == "RGBA":
                r, g, b = source_row[index], source_row[index + 1], source_row[index + 2]
                row.append(_luminance(r, g, b))
            elif pixel_format == "BGR":
                b, g, r = source_row[index], source_row[index + 1], source_row[index + 2]
                row.append(_luminance(r, g, b))
            elif pixel_format == "RGB":
                r, g, b = source_row[index], source_row[index + 1], source_row[index + 2]
                row.append(_luminance(r, g, b))
        rows.append(tuple(row))
    return tuple(rows)


def _channel_count(pixel_format: str) -> int:
    if pixel_format in {"BGRA", "RGBA"}:
        return 4
    if pixel_format in {"BGR", "RGB"}:
        return 3
    if pixel_format in {"GRAY", "GREY", "L"}:
        return 1
    raise LiveBuyWorkflowError(f"Unsupported digit-template crop pixel format: {pixel_format}.")


def _luminance(red: int, green: int, blue: int) -> int:
    return int(round((0.299 * red) + (0.587 * green) + (0.114 * blue)))
