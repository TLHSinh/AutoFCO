from __future__ import annotations

from typing import Protocol

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.ocr.ocr_result import OcrResult


class OcrEngine(Protocol):
    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        """Read OCR text from an image frame and return normalized OCR results."""
