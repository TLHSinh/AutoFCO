from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Callable

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.domain.errors import OcrEngineError
from fc_auto.ocr.ocr_result import OcrBoundingBox, OcrResult


BackendFactory = Callable[[], Any]
FrameConverter = Callable[[ImageFrame], Any]


@dataclass(slots=True)
class PaddleOcrEngine:
    backend: Any | None = None
    backend_factory: BackendFactory | None = None
    frame_converter: FrameConverter | None = None
    use_angle_cls: bool = True
    paddle_kwargs: dict[str, Any] = field(default_factory=dict)
    _uses_default_backend: bool = field(default=False, init=False, repr=False)

    engine_name: str = "paddleocr"

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        if not isinstance(frame, ImageFrame):
            raise OcrEngineError("PaddleOCR requires an ImageFrame input.")

        clean_region_name = self._clean_region_name(region_name)
        backend = self._get_backend()
        backend_input = self._prepare_backend_input(frame)

        try:
            raw_output = self._run_backend(backend, backend_input)
        except OcrEngineError:
            raise
        except Exception as exc:
            raise OcrEngineError(f"PaddleOCR backend failed: {exc}") from exc

        return [
            self._to_result(record, clean_region_name)
            for record in self._iter_output_records(raw_output)
        ]

    def _get_backend(self) -> Any:
        if self.backend is not None:
            return self.backend

        try:
            if self.backend_factory is not None:
                self.backend = self.backend_factory()
            else:
                self.backend = self._create_default_backend()
                self._uses_default_backend = True
        except OcrEngineError:
            raise
        except Exception as exc:
            raise OcrEngineError(f"Could not initialize PaddleOCR backend: {exc}") from exc

        return self.backend

    def _create_default_backend(self) -> Any:
        try:
            from paddleocr import PaddleOCR  # type: ignore[import-not-found]
        except Exception as exc:
            raise OcrEngineError(
                "PaddleOCR is not installed or could not be imported. "
                "Install paddleocr to use the real PaddleOCR backend."
            ) from exc

        return PaddleOCR(**self.paddle_kwargs)

    def _prepare_backend_input(self, frame: ImageFrame) -> Any:
        backend_frame = ImageFrame(
            data=frame.data,
            width=frame.width,
            height=frame.height,
            timestamp=frame.timestamp,
            pixel_format=frame.pixel_format,
            metadata=deepcopy(frame.metadata),
        )

        if self.frame_converter is not None:
            try:
                return self.frame_converter(backend_frame)
            except Exception as exc:
                raise OcrEngineError(f"Could not convert ImageFrame for PaddleOCR: {exc}") from exc

        if self._uses_default_backend:
            return self._frame_to_numpy_array(backend_frame)

        return backend_frame

    def _run_backend(self, backend: Any, backend_input: Any) -> Any:
        if hasattr(backend, "ocr"):
            return backend.ocr(backend_input, cls=self.use_angle_cls)
        if hasattr(backend, "predict"):
            return backend.predict(backend_input)
        if callable(backend):
            return backend(backend_input)
        raise OcrEngineError("PaddleOCR backend must provide an ocr(), predict(), or callable API.")

    def _to_result(self, record: Any, region_name: str) -> OcrResult:
        raw_text, confidence, box = self._parse_record(record)
        normalized_confidence = self._normalize_confidence(confidence, "PaddleOCR confidence")
        bounding_boxes = ()

        if box is not None:
            bounding_boxes = (
                self._to_bounding_box(box, raw_text=raw_text, confidence=normalized_confidence),
            )

        return OcrResult(
            raw_text=raw_text,
            normalized_text=raw_text.strip() or None,
            numeric_value=None,
            confidence=normalized_confidence,
            region_name=region_name,
            engine_name=self.engine_name,
            bounding_boxes=bounding_boxes,
            metadata={"backend": self.engine_name},
        )

    def _parse_record(self, record: Any) -> tuple[str, float | int, Any | None]:
        if isinstance(record, dict):
            text = record.get("text", record.get("raw_text"))
            confidence = record.get("confidence", record.get("score"))
            box = record.get("bbox", record.get("box", record.get("bounding_box")))
            return self._validated_text_confidence(text, confidence, box)

        if isinstance(record, (list, tuple)):
            if len(record) >= 2 and self._looks_like_box(record[0]):
                text_confidence = record[1]
                if isinstance(text_confidence, dict):
                    text = text_confidence.get("text", text_confidence.get("raw_text"))
                    confidence = text_confidence.get("confidence", text_confidence.get("score"))
                elif isinstance(text_confidence, (list, tuple)) and len(text_confidence) >= 2:
                    text = text_confidence[0]
                    confidence = text_confidence[1]
                else:
                    raise OcrEngineError("PaddleOCR output line is missing text/confidence data.")
                return self._validated_text_confidence(text, confidence, record[0])

            if len(record) >= 2 and isinstance(record[0], str):
                return self._validated_text_confidence(record[0], record[1], None)

        raise OcrEngineError("Unsupported PaddleOCR output record format.")

    def _validated_text_confidence(
        self,
        text: Any,
        confidence: Any,
        box: Any | None,
    ) -> tuple[str, float | int, Any | None]:
        if text is None:
            raise OcrEngineError("PaddleOCR output is missing text.")
        if confidence is None:
            raise OcrEngineError("PaddleOCR output is missing confidence.")
        if not isinstance(text, str):
            raise OcrEngineError("PaddleOCR output text must be a string.")
        if not isinstance(confidence, (int, float)):
            raise OcrEngineError("PaddleOCR confidence must be numeric.")
        return text, confidence, box

    def _iter_output_records(self, output: Any) -> list[Any]:
        if output is None:
            return []

        if isinstance(output, dict):
            if "rec_texts" in output:
                return self._records_from_rec_dict(output)
            if "text" in output or "raw_text" in output:
                return [output]
            return []

        if isinstance(output, (list, tuple)):
            if not output:
                return []
            if self._looks_like_record(output):
                return [output]

            records: list[Any] = []
            for item in output:
                records.extend(self._iter_output_records(item))
            return records

        raise OcrEngineError("Unsupported PaddleOCR output format.")

    def _records_from_rec_dict(self, output: dict[str, Any]) -> list[dict[str, Any]]:
        texts = output.get("rec_texts") or []
        scores = output.get("rec_scores") or []
        boxes = output.get("rec_boxes") or output.get("dt_polys") or []

        records = []
        for index, text in enumerate(texts):
            records.append(
                {
                    "text": text,
                    "confidence": scores[index] if index < len(scores) else None,
                    "bbox": boxes[index] if index < len(boxes) else None,
                }
            )
        return records

    def _looks_like_record(self, value: Any) -> bool:
        if not isinstance(value, (list, tuple)) or len(value) < 2:
            return False
        if self._looks_like_box(value[0]):
            return True
        return isinstance(value[0], str) and isinstance(value[1], (int, float))

    def _looks_like_box(self, value: Any) -> bool:
        if isinstance(value, dict):
            return {"x", "y", "width", "height"}.issubset(value)
        if not isinstance(value, (list, tuple)) or len(value) < 4:
            return False
        if all(isinstance(item, (int, float)) for item in value[:4]):
            return True
        return all(
            isinstance(point, (list, tuple))
            and len(point) >= 2
            and isinstance(point[0], (int, float))
            and isinstance(point[1], (int, float))
            for point in value[:4]
        )

    def _to_bounding_box(self, box: Any, *, raw_text: str, confidence: float) -> OcrBoundingBox:
        if isinstance(box, dict):
            return OcrBoundingBox(
                x=int(round(box["x"])),
                y=int(round(box["y"])),
                width=int(round(box["width"])),
                height=int(round(box["height"])),
                text=raw_text,
                confidence=confidence,
            )

        if all(isinstance(item, (int, float)) for item in box[:4]):
            x1, y1, x2, y2 = (float(item) for item in box[:4])
            width = x2 - x1
            height = y2 - y1
            if width <= 0 or height <= 0:
                width = x2
                height = y2
            return OcrBoundingBox(
                x=int(round(x1)),
                y=int(round(y1)),
                width=int(round(width)),
                height=int(round(height)),
                text=raw_text,
                confidence=confidence,
            )

        xs = [float(point[0]) for point in box[:4]]
        ys = [float(point[1]) for point in box[:4]]
        x = min(xs)
        y = min(ys)
        return OcrBoundingBox(
            x=int(round(x)),
            y=int(round(y)),
            width=int(round(max(xs) - x)),
            height=int(round(max(ys) - y)),
            text=raw_text,
            confidence=confidence,
        )

    def _normalize_confidence(self, value: float | int, label: str) -> float:
        confidence = float(value)
        if confidence < 0:
            raise OcrEngineError(f"{label} must not be negative.")
        if confidence <= 1.0:
            return confidence
        if confidence <= 100.0:
            return confidence / 100.0
        raise OcrEngineError(f"{label} must be between 0.0 and 1.0 or 0 and 100.")

    def _clean_region_name(self, region_name: str) -> str:
        if not isinstance(region_name, str) or not region_name.strip():
            raise OcrEngineError("PaddleOCR region name is required.")
        return region_name.strip()

    def _frame_to_numpy_array(self, frame: ImageFrame) -> Any:
        try:
            import numpy as np  # type: ignore[import-not-found]
        except Exception as exc:
            raise OcrEngineError(
                "NumPy is required to convert ImageFrame data for the real PaddleOCR backend."
            ) from exc

        pixel_format = frame.pixel_format.upper()
        channels_by_format = {
            "BGRA": 4,
            "RGBA": 4,
            "BGR": 3,
            "RGB": 3,
            "GRAY": 1,
            "L": 1,
        }
        if pixel_format not in channels_by_format:
            raise OcrEngineError(f"Unsupported ImageFrame pixel format for PaddleOCR: {frame.pixel_format}")

        channels = channels_by_format[pixel_format]
        expected_size = frame.width * frame.height * channels
        if len(frame.data) != expected_size:
            raise OcrEngineError(
                "ImageFrame byte length does not match width, height, and pixel format."
            )

        array = np.frombuffer(frame.data, dtype=np.uint8)
        if channels == 1:
            return array.reshape((frame.height, frame.width))

        array = array.reshape((frame.height, frame.width, channels))
        if pixel_format == "BGRA":
            return array[:, :, :3].copy()
        if pixel_format == "RGBA":
            return array[:, :, [2, 1, 0]].copy()
        if pixel_format == "RGB":
            return array[:, :, [2, 1, 0]].copy()
        return array.copy()
