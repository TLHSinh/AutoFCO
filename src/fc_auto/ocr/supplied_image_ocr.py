from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.capture.region_capture import RegionCaptureError, RegionCaptureService
from fc_auto.domain.errors import (
    OcrReadError,
    PriceParseError,
    RegionConfigError,
    SafetyGuardError,
    SuppliedImageOcrError,
)
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.ocr.ocr_service import OcrService
from fc_auto.ocr.ocr_preprocessing import (
    OcrPreprocessor,
    SUPPORTED_OCR_PREPROCESSING_MODES,
    expand_preprocessing_modes,
    normalize_preprocessing_mode,
)
from fc_auto.ocr.price_parser import PriceParser
from fc_auto.ocr.read_contracts import OcrReadContract, OcrReadContractRegistry
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.region_guard import SafeRegion


ImageLoader = Callable[[Path], ImageFrame]


@dataclass(frozen=True, slots=True)
class SuppliedImageOcrReadResult:
    target_id: str
    region_id: str
    image_path: str
    raw_text: str
    normalized_text: str | None
    parsed_price: int | None
    confidence: float | None
    success: bool
    message: str
    region_bounds: dict[str, int]
    contract: dict[str, Any]
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _required(self.target_id, "target_id"))
        object.__setattr__(self, "region_id", _required(self.region_id, "region_id"))
        object.__setattr__(self, "image_path", _required(self.image_path, "image_path"))
        if not isinstance(self.raw_text, str):
            raise SuppliedImageOcrError("OCR raw text must be a string.")
        if self.normalized_text is not None and not isinstance(self.normalized_text, str):
            raise SuppliedImageOcrError("OCR normalized text must be a string when provided.")
        if self.parsed_price is not None and (
            not isinstance(self.parsed_price, int) or isinstance(self.parsed_price, bool) or self.parsed_price < 0
        ):
            raise SuppliedImageOcrError("Parsed price must be a non-negative integer when provided.")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise SuppliedImageOcrError("OCR confidence must be between 0.0 and 1.0 when provided.")
        if not isinstance(self.success, bool):
            raise SuppliedImageOcrError("OCR read success must be a boolean.")
        object.__setattr__(self, "message", _required(self.message, "message"))
        object.__setattr__(self, "region_bounds", deepcopy(self.region_bounds))
        object.__setattr__(self, "contract", deepcopy(self.contract))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "region_id": self.region_id,
            "image_path": self.image_path,
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "parsed_price": self.parsed_price,
            "confidence": self.confidence,
            "success": self.success,
            "message": self.message,
            "region_bounds": deepcopy(self.region_bounds),
            "contract": deepcopy(self.contract),
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class SuppliedImageOcrCalibrationReport:
    image_path: str
    success: bool
    results: tuple[SuppliedImageOcrReadResult, ...]
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "image_path", _required(self.image_path, "image_path"))
        object.__setattr__(self, "results", tuple(self.results))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "image_path": self.image_path,
            "success": self.success,
            "results": [result.to_dict() for result in self.results],
            "created_at": self.created_at.isoformat(),
            "metadata": deepcopy(self.metadata),
        }


class SuppliedImageOcrPipeline:
    def __init__(
        self,
        *,
        ocr_service: OcrService | None = None,
        region_config_path: Path | str = "configs/regions/fc_online_regions.example.yaml",
        region_loader: RegionConfigLoader | None = None,
        registry: OcrReadContractRegistry | None = None,
        crop_service: RegionCaptureService | None = None,
        image_loader: ImageLoader | None = None,
        selected_engine: str = "none",
        engine_status: dict[str, Any] | None = None,
        preprocessing_mode: str = "none",
        preprocessor: OcrPreprocessor | None = None,
    ) -> None:
        self._ocr_service = ocr_service
        self._region_config_path = Path(region_config_path)
        self._region_loader = region_loader or RegionConfigLoader()
        self._registry = registry or OcrReadContractRegistry()
        self._crop_service = crop_service or RegionCaptureService(screen_capture_service=None)
        self._image_loader = image_loader or load_supplied_image
        self._selected_engine = selected_engine
        self._engine_status = deepcopy(engine_status or {})
        self._preprocessing_mode = normalize_preprocessing_mode(preprocessing_mode)
        self._preprocessor = preprocessor or OcrPreprocessor()
        self._regions: dict[str, SafeRegion] | None = None

    def read_target(
        self,
        image_path: Path | str,
        target_id: str,
        *,
        preprocessing_mode: str | None = None,
    ) -> SuppliedImageOcrReadResult:
        image_file = self._validate_image_path(image_path)
        contract = self._registry.get(target_id)
        frame = self._load_image(image_file)
        region = self._get_region(contract.region_id)
        cropped = self._crop_region(frame, region)
        preprocessed = self._preprocess(cropped, preprocessing_mode or self._preprocessing_mode)
        return self._recognize(
            preprocessed.frame,
            image_file=image_file,
            contract=contract,
            region=region,
            preprocessing=preprocessed.to_dict(),
        )

    def read_targets(
        self,
        image_path: Path | str,
        target_ids: tuple[str, ...] | list[str] | None = None,
        *,
        preprocessing_mode: str | None = None,
    ) -> SuppliedImageOcrCalibrationReport:
        image_file = self._validate_image_path(image_path)
        targets = tuple(target_ids) if target_ids is not None else tuple(contract.key for contract in self._registry.all())
        clean_mode = preprocessing_mode or self._preprocessing_mode
        results = tuple(self.read_target(image_file, target, preprocessing_mode=clean_mode) for target in targets)
        return SuppliedImageOcrCalibrationReport(
            image_path=str(image_file),
            success=all(result.success for result in results),
            results=results,
            metadata={
                "target_count": len(results),
                "supplied_image_only": True,
                "preprocessing_mode": normalize_preprocessing_mode(clean_mode),
            },
        )

    def compare_preprocessing(
        self,
        image_path: Path | str,
        target_id: str,
        *,
        preprocessing_modes: tuple[str, ...] | list[str] | None = None,
    ) -> SuppliedImageOcrCalibrationReport:
        image_file = self._validate_image_path(image_path)
        modes = tuple(preprocessing_modes) if preprocessing_modes is not None else SUPPORTED_OCR_PREPROCESSING_MODES
        expanded_modes: list[str] = []
        for mode in modes:
            expanded_modes.extend(expand_preprocessing_modes(mode))
        deduped_modes = tuple(dict.fromkeys(expanded_modes))
        results = tuple(
            self.read_target(image_file, target_id, preprocessing_mode=mode)
            for mode in deduped_modes
        )
        return SuppliedImageOcrCalibrationReport(
            image_path=str(image_file),
            success=any(result.success for result in results),
            results=results,
            metadata={
                "target_id": target_id,
                "mode_count": len(results),
                "preprocessing_modes": deduped_modes,
                "compare_preprocessing": True,
                "supplied_image_only": True,
            },
        )

    def _recognize(
        self,
        frame: ImageFrame,
        *,
        image_file: Path,
        contract: OcrReadContract,
        region: SafeRegion,
        preprocessing: dict[str, Any],
    ) -> SuppliedImageOcrReadResult:
        if self._ocr_service is None:
            return self._failure_result(
                image_file=image_file,
                contract=contract,
                region=region,
                message=self._unconfigured_message(),
                preprocessing=preprocessing,
                metadata={"ocr_unavailable": True},
            )

        try:
            ocr_results = self._ocr_service.recognize(frame, region_name=contract.region_id)
        except OcrReadError as exc:
            return self._failure_result(
                image_file=image_file,
                contract=contract,
                region=region,
                message=f"OCR service failed: {exc}",
                preprocessing=preprocessing,
                metadata={"ocr_error": type(exc).__name__},
            )

        raw_text, normalized_text, confidence, engine_names = self._summarize_ocr_results(ocr_results)
        if not raw_text.strip():
            return self._failure_result(
                image_file=image_file,
                contract=contract,
                region=region,
                message="OCR returned no readable text.",
                raw_text=raw_text,
                normalized_text=normalized_text,
                confidence=confidence,
                preprocessing=preprocessing,
                metadata={"engine_names": engine_names},
            )

        parsed_price = self._parse_price_if_applicable(contract, raw_text)
        if contract.value_type in {"price", "price_input"} and parsed_price is None:
            return self._failure_result(
                image_file=image_file,
                contract=contract,
                region=region,
                message="OCR text could not be parsed as a price.",
                raw_text=raw_text,
                normalized_text=normalized_text,
                confidence=confidence,
                preprocessing=preprocessing,
                metadata={"engine_names": engine_names},
            )

        return SuppliedImageOcrReadResult(
            target_id=contract.key,
            region_id=contract.region_id,
            image_path=str(image_file),
            raw_text=raw_text,
            normalized_text=normalized_text,
            parsed_price=parsed_price,
            confidence=confidence,
            success=True,
            message="Supplied-image OCR read completed.",
            region_bounds=self._region_bounds(region),
            contract=contract.to_dict(),
            metadata={
                "value_type": contract.value_type,
                "result_count": len(ocr_results),
                "supplied_image_only": True,
                "selected_engine": self._selected_engine,
                "engine_status": deepcopy(self._engine_status),
                "engine_names": engine_names,
                "preprocessing": deepcopy(preprocessing),
                "parse_success": parsed_price is not None if contract.value_type in {"price", "price_input"} else None,
            },
        )

    def _parse_price_if_applicable(self, contract: OcrReadContract, raw_text: str) -> int | None:
        if contract.value_type not in {"price", "price_input", "order_row"}:
            return None
        try:
            return PriceParser().parse(raw_text)
        except PriceParseError:
            return None

    def _summarize_ocr_results(self, results: list[OcrResult]) -> tuple[str, str | None, float | None, tuple[str, ...]]:
        raw_parts = [result.raw_text.strip() for result in results if result.raw_text.strip()]
        normalized_parts = [
            result.normalized_text.strip()
            for result in results
            if result.normalized_text is not None and result.normalized_text.strip()
        ]
        confidence = max((result.confidence for result in results), default=None)
        engine_names = tuple(
            dict.fromkeys(
                result.engine_name
                for result in results
                if result.engine_name is not None and result.engine_name.strip()
            )
        )
        raw_text = " ".join(raw_parts)
        normalized_text = " ".join(normalized_parts) if normalized_parts else (raw_text or None)
        return raw_text, normalized_text, confidence, engine_names

    def _failure_result(
        self,
        *,
        image_file: Path,
        contract: OcrReadContract,
        region: SafeRegion,
        message: str,
        raw_text: str = "",
        normalized_text: str | None = None,
        confidence: float | None = None,
        preprocessing: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SuppliedImageOcrReadResult:
        return SuppliedImageOcrReadResult(
            target_id=contract.key,
            region_id=contract.region_id,
            image_path=str(image_file),
            raw_text=raw_text,
            normalized_text=normalized_text,
            parsed_price=None,
            confidence=confidence,
            success=False,
            message=message,
            region_bounds=self._region_bounds(region),
            contract=contract.to_dict(),
            metadata={
                "value_type": contract.value_type,
                "supplied_image_only": True,
                "selected_engine": self._selected_engine,
                "engine_status": deepcopy(self._engine_status),
                "preprocessing": deepcopy(preprocessing or {}),
                "parse_success": False if contract.value_type in {"price", "price_input"} else None,
                **deepcopy(metadata or {}),
            },
        )

    def _unconfigured_message(self) -> str:
        status_message = self._engine_status.get("message")
        if isinstance(status_message, str) and status_message.strip():
            return status_message.strip()
        return "OCR service is not configured; choose an OCR backend or inject a fake service."

    def _get_region(self, region_id: str) -> SafeRegion:
        if self._regions is None:
            try:
                self._regions = self._region_loader.load_from_path(self._region_config_path)
            except RegionConfigError:
                raise
            except Exception as exc:
                raise SuppliedImageOcrError(f"Could not load region config: {exc}") from exc
        try:
            return self._regions[region_id]
        except KeyError as exc:
            raise SuppliedImageOcrError(f"OCR target region {region_id!r} is not configured.") from exc

    def _crop_region(self, frame: ImageFrame, region: SafeRegion) -> ImageFrame:
        try:
            return self._crop_service.crop_frame(frame, self._region_capture_mapping(region))
        except RegionCaptureError as exc:
            raise SuppliedImageOcrError(f"Could not crop supplied image region {region.region_id!r}: {exc}") from exc

    def _preprocess(self, frame: ImageFrame, mode: str):
        try:
            return self._preprocessor.apply(frame, mode)
        except SuppliedImageOcrError:
            raise
        except Exception as exc:
            raise SuppliedImageOcrError(f"Could not preprocess supplied image crop: {exc}") from exc

    def _load_image(self, path: Path) -> ImageFrame:
        try:
            return self._image_loader(path)
        except SuppliedImageOcrError:
            raise
        except Exception as exc:
            raise SuppliedImageOcrError(f"Could not load supplied image {path}: {exc}") from exc

    def _validate_image_path(self, path: Path | str) -> Path:
        image_file = Path(path)
        if not image_file.exists():
            raise SuppliedImageOcrError(f"Supplied image path does not exist: {image_file}.")
        if not image_file.is_file():
            raise SuppliedImageOcrError(f"Supplied image path is not a file: {image_file}.")
        return image_file

    def _region_capture_mapping(self, region: SafeRegion) -> dict[str, int | str]:
        return {
            "name": region.region_id,
            "x": region.x,
            "y": region.y,
            "width": region.width,
            "height": region.height,
        }

    def _region_bounds(self, region: SafeRegion) -> dict[str, int]:
        return {
            "x": region.x,
            "y": region.y,
            "width": region.width,
            "height": region.height,
        }


def load_supplied_image(path: Path | str) -> ImageFrame:
    image_path = Path(path)
    try:
        from PIL import Image  # type: ignore[import-not-found]
    except Exception:
        return _load_bmp_image(image_path)

    try:
        with Image.open(image_path) as image:
            rgba = image.convert("RGBA")
            return ImageFrame(
                data=rgba.tobytes(),
                width=rgba.width,
                height=rgba.height,
                pixel_format="RGBA",
                metadata={"source_path": str(image_path), "loader": "Pillow"},
            )
    except Exception as exc:
        raise SuppliedImageOcrError(f"Could not load supplied image with Pillow: {exc}") from exc


def _load_bmp_image(path: Path) -> ImageFrame:
    data = path.read_bytes()
    if len(data) < 54 or data[:2] != b"BM":
        raise SuppliedImageOcrError(
            "Pillow is not installed and the supplied image is not a supported uncompressed BMP."
        )
    pixel_offset = int.from_bytes(data[10:14], "little")
    dib_size = int.from_bytes(data[14:18], "little")
    if dib_size < 40:
        raise SuppliedImageOcrError("Unsupported BMP DIB header.")
    width = int.from_bytes(data[18:22], "little", signed=True)
    height = int.from_bytes(data[22:26], "little", signed=True)
    planes = int.from_bytes(data[26:28], "little")
    bits_per_pixel = int.from_bytes(data[28:30], "little")
    compression = int.from_bytes(data[30:34], "little")
    if planes != 1 or compression != 0 or bits_per_pixel not in {24, 32}:
        raise SuppliedImageOcrError("Only uncompressed 24-bit or 32-bit BMP images are supported without Pillow.")
    if width <= 0 or height == 0:
        raise SuppliedImageOcrError("BMP image dimensions are invalid.")

    absolute_height = abs(height)
    source_channels = bits_per_pixel // 8
    row_stride = ((width * bits_per_pixel + 31) // 32) * 4
    rows: list[bytes] = []
    top_down = height < 0
    for output_row in range(absolute_height):
        source_row = output_row if top_down else absolute_height - output_row - 1
        start = pixel_offset + (source_row * row_stride)
        row = data[start : start + (width * source_channels)]
        if len(row) < width * source_channels:
            raise SuppliedImageOcrError("BMP pixel data is incomplete.")
        if source_channels == 4:
            rows.append(row)
        else:
            converted = bytearray()
            for index in range(0, len(row), 3):
                converted.extend(row[index : index + 3])
                converted.append(255)
            rows.append(bytes(converted))

    return ImageFrame(
        data=b"".join(rows),
        width=width,
        height=absolute_height,
        pixel_format="BGRA",
        metadata={"source_path": str(path), "loader": "bmp"},
    )


def _required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SuppliedImageOcrError(f"{field_name} must be a non-empty string.")
    return value.strip()
