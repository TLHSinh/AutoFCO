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
class TesseractEngine:
    backend: Any | None = None
    backend_factory: BackendFactory | None = None
    frame_converter: FrameConverter | None = None
    lang: str | None = None
    config: str = ""
    tesseract_kwargs: dict[str, Any] = field(default_factory=dict)
    _uses_default_backend: bool = field(default=False, init=False, repr=False)

    engine_name: str = "tesseract"

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        if not isinstance(frame, ImageFrame):
            raise OcrEngineError("Tesseract requires an ImageFrame input.")

        clean_region_name = self._clean_region_name(region_name)
        backend = self._get_backend()
        backend_input = self._prepare_backend_input(frame)

        try:
            raw_output = self._run_backend(backend, backend_input)
        except OcrEngineError:
            raise
        except Exception as exc:
            raise OcrEngineError(f"Tesseract backend failed: {exc}") from exc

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
            raise OcrEngineError(f"Could not initialize Tesseract backend: {exc}") from exc

        return self.backend

    def _create_default_backend(self) -> Any:
        try:
            import pytesseract  # type: ignore[import-not-found]
        except Exception as exc:
            raise OcrEngineError(
                "pytesseract is not installed or could not be imported. "
                "Install pytesseract and the native Tesseract binary to use the real backend."
            ) from exc

        return pytesseract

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
                raise OcrEngineError(f"Could not convert ImageFrame for Tesseract: {exc}") from exc

        if self._uses_default_backend:
            return self._frame_to_numpy_array(backend_frame)

        return backend_frame

    def _run_backend(self, backend: Any, backend_input: Any) -> Any:
        if hasattr(backend, "image_to_data"):
            output_type = self._get_tesseract_dict_output_type(backend)
            return backend.image_to_data(
                backend_input,
                output_type=output_type,
                lang=self.lang,
                config=self.config,
                **self.tesseract_kwargs,
            )
        if hasattr(backend, "recognize"):
            return backend.recognize(backend_input)
        if callable(backend):
            return backend(backend_input)
        raise OcrEngineError("Tesseract backend must provide image_to_data(), recognize(), or callable API.")

    def _get_tesseract_dict_output_type(self, backend: Any) -> Any:
        output = getattr(backend, "Output", None)
        if output is not None and hasattr(output, "DICT"):
            return output.DICT
        return "dict"

    def _to_result(self, record: dict[str, Any], region_name: str) -> OcrResult:
        raw_text = record["text"]
        normalized_confidence = self._normalize_confidence(
            record["confidence"],
            "Tesseract confidence",
        )
        box = record.get("bbox")
        bounding_boxes = ()

        if box is not None:
            bounding_boxes = (
                OcrBoundingBox(
                    x=int(round(float(box["x"]))),
                    y=int(round(float(box["y"]))),
                    width=int(round(float(box["width"]))),
                    height=int(round(float(box["height"]))),
                    text=raw_text,
                    confidence=normalized_confidence,
                ),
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

    def _iter_output_records(self, output: Any) -> list[dict[str, Any]]:
        if output is None:
            return []

        if isinstance(output, dict):
            if self._is_tesseract_data_dict(output):
                return self._records_from_tesseract_data_dict(output)
            if "text" in output or "raw_text" in output:
                return [self._record_from_mapping(output)]
            return []

        if isinstance(output, str):
            if not output.strip():
                return []
            raise OcrEngineError("Tesseract text output is missing confidence.")

        if isinstance(output, (list, tuple)):
            records: list[dict[str, Any]] = []
            for item in output:
                records.extend(self._iter_output_records(item))
            return records

        raise OcrEngineError("Unsupported Tesseract output format.")

    def _is_tesseract_data_dict(self, output: dict[str, Any]) -> bool:
        return isinstance(output.get("text"), list)

    def _records_from_tesseract_data_dict(self, output: dict[str, Any]) -> list[dict[str, Any]]:
        texts = output.get("text") or []
        confidences = output.get("conf")
        if confidences is None:
            confidences = output.get("confidence")
        if confidences is None:
            raise OcrEngineError("Tesseract output is missing confidence.")

        records: list[dict[str, Any]] = []
        for index, text in enumerate(texts):
            raw_text = "" if text is None else str(text)
            if not raw_text.strip():
                continue

            confidence = self._sequence_value(confidences, index, "confidence")
            if self._is_ignored_confidence(confidence):
                continue

            records.append(
                {
                    "text": raw_text,
                    "confidence": confidence,
                    "bbox": self._bbox_from_data_dict(output, index),
                }
            )
        return records

    def _record_from_mapping(self, output: dict[str, Any]) -> dict[str, Any]:
        text = output.get("text", output.get("raw_text"))
        confidence = output.get("confidence", output.get("conf"))
        box = output.get("bbox", output.get("box", output.get("bounding_box")))
        return self._validated_text_confidence(text, confidence, box)

    def _validated_text_confidence(
        self,
        text: Any,
        confidence: Any,
        box: Any | None,
    ) -> dict[str, Any]:
        if text is None:
            raise OcrEngineError("Tesseract output is missing text.")
        if confidence is None:
            raise OcrEngineError("Tesseract output is missing confidence.")
        if not isinstance(text, str):
            raise OcrEngineError("Tesseract output text must be a string.")
        if not isinstance(confidence, (int, float, str)):
            raise OcrEngineError("Tesseract confidence must be numeric.")
        if not text.strip():
            return {"text": text, "confidence": confidence, "bbox": box}
        return {"text": text, "confidence": confidence, "bbox": box}

    def _bbox_from_data_dict(self, output: dict[str, Any], index: int) -> dict[str, Any] | None:
        keys = ("left", "top", "width", "height")
        if not all(key in output for key in keys):
            return None

        return {
            "x": self._sequence_value(output["left"], index, "left"),
            "y": self._sequence_value(output["top"], index, "top"),
            "width": self._sequence_value(output["width"], index, "width"),
            "height": self._sequence_value(output["height"], index, "height"),
        }

    def _sequence_value(self, values: Any, index: int, name: str) -> Any:
        if not isinstance(values, (list, tuple)):
            raise OcrEngineError(f"Tesseract output {name} must be a sequence.")
        if index >= len(values):
            raise OcrEngineError(f"Tesseract output is missing {name} for text item.")
        return values[index]

    def _is_ignored_confidence(self, value: Any) -> bool:
        try:
            return float(value) < 0
        except (TypeError, ValueError):
            return False

    def _normalize_confidence(self, value: float | int | str, label: str) -> float:
        try:
            confidence = float(value)
        except (TypeError, ValueError) as exc:
            raise OcrEngineError(f"{label} must be numeric.") from exc

        if confidence < 0:
            raise OcrEngineError(f"{label} must not be negative.")
        if confidence <= 1.0:
            return confidence
        if confidence <= 100.0:
            return confidence / 100.0
        raise OcrEngineError(f"{label} must be between 0.0 and 1.0 or 0 and 100.")

    def _clean_region_name(self, region_name: str) -> str:
        if not isinstance(region_name, str) or not region_name.strip():
            raise OcrEngineError("Tesseract region name is required.")
        return region_name.strip()

    def _frame_to_numpy_array(self, frame: ImageFrame) -> Any:
        try:
            import numpy as np  # type: ignore[import-not-found]
        except Exception as exc:
            raise OcrEngineError(
                "NumPy is required to convert ImageFrame data for the real Tesseract backend."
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
            raise OcrEngineError(f"Unsupported ImageFrame pixel format for Tesseract: {frame.pixel_format}")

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
