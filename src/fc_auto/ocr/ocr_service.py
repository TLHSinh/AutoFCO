from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.domain.errors import OcrEngineError, OcrServiceError
from fc_auto.ocr.ocr_engine import OcrEngine
from fc_auto.ocr.ocr_result import OcrResult


@dataclass(slots=True)
class OcrService:
    primary_engine: OcrEngine
    fallback_engine: OcrEngine | None = None
    confidence_threshold: float = 0.0
    fallback_on_empty: bool = True
    fallback_on_low_confidence: bool = True

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence_threshold <= 1.0:
            raise OcrServiceError("OCR confidence threshold must be between 0.0 and 1.0.")

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        if not isinstance(frame, ImageFrame):
            raise OcrServiceError("OCR service requires an ImageFrame input.")
        if not isinstance(region_name, str) or not region_name.strip():
            raise OcrServiceError("OCR service region name is required.")

        clean_region_name = region_name.strip()

        try:
            primary_results = self._recognize_with_engine(
                self.primary_engine,
                frame,
                region_name=clean_region_name,
            )
        except OcrEngineError as exc:
            if self.fallback_engine is None:
                raise OcrServiceError(f"Primary OCR engine failed: {exc}") from exc
            return self._recognize_with_fallback(frame, clean_region_name, reason="primary_failed")

        if not primary_results and self.fallback_on_empty and self.fallback_engine is not None:
            return self._recognize_with_fallback(frame, clean_region_name, reason="primary_empty")

        if (
            primary_results
            and self.fallback_on_low_confidence
            and self.fallback_engine is not None
            and not self._has_result_meeting_threshold(primary_results)
        ):
            return self._recognize_with_fallback(frame, clean_region_name, reason="primary_low_confidence")

        return primary_results

    def _recognize_with_fallback(
        self,
        frame: ImageFrame,
        region_name: str,
        *,
        reason: str,
    ) -> list[OcrResult]:
        if self.fallback_engine is None:
            return []

        try:
            return self._recognize_with_engine(self.fallback_engine, frame, region_name=region_name)
        except OcrEngineError as exc:
            raise OcrServiceError(f"Fallback OCR engine failed after {reason}: {exc}") from exc

    def _recognize_with_engine(
        self,
        engine: OcrEngine,
        frame: ImageFrame,
        *,
        region_name: str,
    ) -> list[OcrResult]:
        results = engine.recognize(
            self._copy_frame(frame),
            region_name=region_name,
        )
        if not isinstance(results, list):
            raise OcrServiceError("OCR engine must return a list of OcrResult objects.")
        for result in results:
            if not isinstance(result, OcrResult):
                raise OcrServiceError("OCR engine returned a non-OcrResult item.")
        return results

    def _has_result_meeting_threshold(self, results: list[OcrResult]) -> bool:
        return any(result.meets_confidence(self.confidence_threshold) for result in results)

    def _copy_frame(self, frame: ImageFrame) -> ImageFrame:
        return ImageFrame(
            data=frame.data,
            width=frame.width,
            height=frame.height,
            timestamp=frame.timestamp,
            pixel_format=frame.pixel_format,
            metadata=deepcopy(frame.metadata),
        )
