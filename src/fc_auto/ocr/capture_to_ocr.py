from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.capture.region_capture import RegionCaptureError, RegionCaptureService
from fc_auto.capture.screen_capture_service import ScreenCaptureService
from fc_auto.capture.screenshot_store import ScreenshotStore, ScreenshotStoreError
from fc_auto.domain.errors import OcrReadError, PriceParseError, RegionConfigError, SuppliedImageOcrError
from fc_auto.ocr.ocr_preprocessing import OcrPreprocessor, normalize_preprocessing_mode
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.ocr.ocr_service import OcrService
from fc_auto.ocr.price_parser import PriceParser
from fc_auto.ocr.read_contracts import OcrReadContract, OcrReadContractRegistry
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.region_guard import SafeRegion


BUY_CAPTURE_OCR_TARGETS = ("buy.max_price", "buy.price_input", "buy.order_table_last_row")
SELL_CAPTURE_OCR_TARGETS = ("sell.min_price", "sell.price_input", "sell.order_table_first_row")
ALL_CAPTURE_OCR_TARGETS = BUY_CAPTURE_OCR_TARGETS + SELL_CAPTURE_OCR_TARGETS


@dataclass(frozen=True, slots=True)
class CaptureToOcrReadResult:
    target_id: str
    region_id: str
    raw_text: str
    normalized_text: str | None
    parsed_price: int | None
    confidence: float | None
    success: bool
    message: str
    region_bounds: dict[str, int]
    contract: dict[str, Any]
    crop_saved_path: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _required(self.target_id, "target_id"))
        object.__setattr__(self, "region_id", _required(self.region_id, "region_id"))
        if not isinstance(self.raw_text, str):
            raise SuppliedImageOcrError("Capture-to-OCR raw text must be a string.")
        if self.normalized_text is not None and not isinstance(self.normalized_text, str):
            raise SuppliedImageOcrError("Capture-to-OCR normalized text must be a string when provided.")
        if self.parsed_price is not None and (
            not isinstance(self.parsed_price, int) or isinstance(self.parsed_price, bool) or self.parsed_price < 0
        ):
            raise SuppliedImageOcrError("Capture-to-OCR parsed price must be a non-negative integer when provided.")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise SuppliedImageOcrError("Capture-to-OCR confidence must be between 0.0 and 1.0 when provided.")
        if not isinstance(self.success, bool):
            raise SuppliedImageOcrError("Capture-to-OCR success must be a boolean.")
        object.__setattr__(self, "message", _required(self.message, "message"))
        object.__setattr__(self, "region_bounds", deepcopy(self.region_bounds))
        object.__setattr__(self, "contract", deepcopy(self.contract))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "region_id": self.region_id,
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "parsed_price": self.parsed_price,
            "confidence": self.confidence,
            "success": self.success,
            "message": self.message,
            "region_bounds": deepcopy(self.region_bounds),
            "contract": deepcopy(self.contract),
            "crop_saved_path": self.crop_saved_path,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class CaptureToOcrReport:
    workflow: str
    success: bool
    results: tuple[CaptureToOcrReadResult, ...]
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "workflow", _workflow_filter(self.workflow))
        if not isinstance(self.success, bool):
            raise SuppliedImageOcrError("Capture-to-OCR report success must be a boolean.")
        object.__setattr__(self, "results", tuple(self.results))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow": self.workflow,
            "success": self.success,
            "results": [result.to_dict() for result in self.results],
            "created_at": self.created_at.isoformat(),
            "metadata": deepcopy(self.metadata),
        }


class CaptureToOcrDryRunService:
    def __init__(
        self,
        *,
        screen_capture_service: ScreenCaptureService | None = None,
        region_capture_service: RegionCaptureService | None = None,
        ocr_service: OcrService | None = None,
        region_config_path: Path | str = "configs/regions/fc_online_regions.example.yaml",
        region_loader: RegionConfigLoader | None = None,
        registry: OcrReadContractRegistry | None = None,
        screenshot_store: ScreenshotStore | None = None,
        selected_engine: str = "none",
        engine_status: dict[str, Any] | None = None,
        preprocessing_mode: str = "none",
        preprocessor: OcrPreprocessor | None = None,
    ) -> None:
        self._screen_capture_service = screen_capture_service or ScreenCaptureService()
        self._region_capture_service = region_capture_service or RegionCaptureService(
            screen_capture_service=self._screen_capture_service
        )
        self._ocr_service = ocr_service
        self._region_config_path = Path(region_config_path)
        self._region_loader = region_loader or RegionConfigLoader()
        self._registry = registry or OcrReadContractRegistry()
        self._screenshot_store = screenshot_store
        self._selected_engine = selected_engine
        self._engine_status = deepcopy(engine_status or {})
        self._preprocessing_mode = normalize_preprocessing_mode(preprocessing_mode)
        self._preprocessor = preprocessor or OcrPreprocessor()
        self._regions: dict[str, SafeRegion] | None = None

    def capture_workflow(
        self,
        workflow: str,
        *,
        monitor_index: int | None = None,
        preprocessing_mode: str | None = None,
        save_crops: bool = False,
        crop_output_dir: Path | str = Path("exports/captures"),
        resolved_regions: Mapping[str, SafeRegion] | None = None,
    ) -> CaptureToOcrReport:
        clean_workflow = _workflow_filter(workflow)
        return self.capture_targets(
            targets_for_workflow(clean_workflow),
            workflow=clean_workflow,
            monitor_index=monitor_index,
            preprocessing_mode=preprocessing_mode,
            save_crops=save_crops,
            crop_output_dir=crop_output_dir,
            resolved_regions=resolved_regions,
        )

    def capture_targets(
        self,
        target_ids: tuple[str, ...] | list[str],
        *,
        workflow: str = "all",
        monitor_index: int | None = None,
        preprocessing_mode: str | None = None,
        save_crops: bool = False,
        crop_output_dir: Path | str = Path("exports/captures"),
        resolved_regions: Mapping[str, SafeRegion] | None = None,
    ) -> CaptureToOcrReport:
        targets = tuple(target_ids)
        if not targets:
            raise SuppliedImageOcrError("At least one capture-to-OCR target is required.")
        clean_mode = normalize_preprocessing_mode(preprocessing_mode or self._preprocessing_mode)
        source_frame = self._capture_source_frame(monitor_index)
        results = tuple(
            self._read_target_from_frame(
                source_frame,
                target_id,
                preprocessing_mode=clean_mode,
                save_crops=save_crops,
                crop_output_dir=Path(crop_output_dir),
                resolved_regions=resolved_regions,
            )
            for target_id in targets
        )
        return CaptureToOcrReport(
            workflow=workflow,
            success=all(result.success for result in results),
            results=results,
            metadata={
                "target_count": len(results),
                "targets": targets,
                "live_capture_requested": True,
                "capture_to_ocr_dry_run": True,
                "monitor_index": monitor_index,
                "preprocessing_mode": clean_mode,
                "selected_engine": self._selected_engine,
                "save_crops": save_crops,
                "dynamic_regions": bool(resolved_regions),
            },
        )

    def _capture_source_frame(self, monitor_index: int | None) -> ImageFrame:
        try:
            if monitor_index is None or monitor_index == 0:
                return self._screen_capture_service.capture_full_screen()
            return self._screen_capture_service.capture_monitor(monitor_index)
        except Exception as exc:
            raise SuppliedImageOcrError(f"Could not capture source frame for OCR dry-run: {exc}") from exc

    def _read_target_from_frame(
        self,
        source_frame: ImageFrame,
        target_id: str,
        *,
        preprocessing_mode: str,
        save_crops: bool,
        crop_output_dir: Path,
        resolved_regions: Mapping[str, SafeRegion] | None,
    ) -> CaptureToOcrReadResult:
        contract = self._registry.get(target_id)
        region = self._get_region(contract.region_id, resolved_regions=resolved_regions)
        crop = self._crop_region(source_frame, region)
        crop_saved_path = self._save_crop(crop, contract, crop_output_dir) if save_crops else None
        preprocessed = self._preprocess(crop, preprocessing_mode)
        return self._recognize(
            preprocessed.frame,
            contract=contract,
            region=region,
            crop_saved_path=str(crop_saved_path) if crop_saved_path is not None else None,
            crop_metadata=deepcopy(crop.metadata),
            preprocessing=preprocessed.to_dict(),
        )

    def _recognize(
        self,
        frame: ImageFrame,
        *,
        contract: OcrReadContract,
        region: SafeRegion,
        crop_saved_path: str | None,
        crop_metadata: dict[str, Any],
        preprocessing: dict[str, Any],
    ) -> CaptureToOcrReadResult:
        if self._ocr_service is None:
            return self._failure_result(
                contract=contract,
                region=region,
                message=self._unconfigured_message(),
                crop_saved_path=crop_saved_path,
                crop_metadata=crop_metadata,
                preprocessing=preprocessing,
                metadata={"ocr_unavailable": True},
            )
        try:
            ocr_results = self._ocr_service.recognize(frame, region_name=contract.region_id)
        except OcrReadError as exc:
            return self._failure_result(
                contract=contract,
                region=region,
                message=f"OCR service failed: {exc}",
                crop_saved_path=crop_saved_path,
                crop_metadata=crop_metadata,
                preprocessing=preprocessing,
                metadata={"ocr_error": type(exc).__name__},
            )

        raw_text, normalized_text, confidence, engine_names = _summarize_ocr_results(ocr_results)
        if not raw_text.strip():
            return self._failure_result(
                contract=contract,
                region=region,
                message="OCR returned no readable text.",
                raw_text=raw_text,
                normalized_text=normalized_text,
                confidence=confidence,
                crop_saved_path=crop_saved_path,
                crop_metadata=crop_metadata,
                preprocessing=preprocessing,
                metadata={"engine_names": engine_names},
            )

        parsed_price = _parse_price_if_applicable(contract, raw_text)
        if contract.value_type in {"price", "price_input"} and parsed_price is None:
            return self._failure_result(
                contract=contract,
                region=region,
                message="OCR text could not be parsed as a price.",
                raw_text=raw_text,
                normalized_text=normalized_text,
                confidence=confidence,
                crop_saved_path=crop_saved_path,
                crop_metadata=crop_metadata,
                preprocessing=preprocessing,
                metadata={"engine_names": engine_names},
            )

        return CaptureToOcrReadResult(
            target_id=contract.key,
            region_id=contract.region_id,
            raw_text=raw_text,
            normalized_text=normalized_text,
            parsed_price=parsed_price,
            confidence=confidence,
            success=True,
            message="Capture-to-OCR dry-run read completed.",
            region_bounds=_region_bounds(region),
            contract=contract.to_dict(),
            crop_saved_path=crop_saved_path,
            metadata={
                "value_type": contract.value_type,
                "result_count": len(ocr_results),
                "live_capture_requested": True,
                "capture_to_ocr_dry_run": True,
                "selected_engine": self._selected_engine,
                "engine_status": deepcopy(self._engine_status),
                "engine_names": engine_names,
                "preprocessing": deepcopy(preprocessing),
                "crop_metadata": deepcopy(crop_metadata),
                "parse_success": parsed_price is not None if contract.value_type in {"price", "price_input"} else None,
            },
        )

    def _failure_result(
        self,
        *,
        contract: OcrReadContract,
        region: SafeRegion,
        message: str,
        raw_text: str = "",
        normalized_text: str | None = None,
        confidence: float | None = None,
        crop_saved_path: str | None,
        crop_metadata: dict[str, Any],
        preprocessing: dict[str, Any],
        metadata: dict[str, Any] | None = None,
    ) -> CaptureToOcrReadResult:
        return CaptureToOcrReadResult(
            target_id=contract.key,
            region_id=contract.region_id,
            raw_text=raw_text,
            normalized_text=normalized_text,
            parsed_price=None,
            confidence=confidence,
            success=False,
            message=message,
            region_bounds=_region_bounds(region),
            contract=contract.to_dict(),
            crop_saved_path=crop_saved_path,
            metadata={
                "value_type": contract.value_type,
                "live_capture_requested": True,
                "capture_to_ocr_dry_run": True,
                "selected_engine": self._selected_engine,
                "engine_status": deepcopy(self._engine_status),
                "preprocessing": deepcopy(preprocessing),
                "crop_metadata": deepcopy(crop_metadata),
                "parse_success": False if contract.value_type in {"price", "price_input"} else None,
                **deepcopy(metadata or {}),
            },
        )

    def _get_region(
        self,
        region_id: str,
        *,
        resolved_regions: Mapping[str, SafeRegion] | None = None,
    ) -> SafeRegion:
        if resolved_regions is not None and region_id in resolved_regions:
            return resolved_regions[region_id]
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
            return self._region_capture_service.crop_frame(frame, _region_capture_mapping(region))
        except RegionCaptureError as exc:
            raise SuppliedImageOcrError(f"Could not crop captured OCR region {region.region_id!r}: {exc}") from exc

    def _preprocess(self, frame: ImageFrame, mode: str):
        try:
            return self._preprocessor.apply(frame, mode)
        except SuppliedImageOcrError:
            raise
        except Exception as exc:
            raise SuppliedImageOcrError(f"Could not preprocess captured OCR crop: {exc}") from exc

    def _save_crop(self, crop: ImageFrame, contract: OcrReadContract, crop_output_dir: Path) -> Path:
        store = self._screenshot_store or ScreenshotStore(output_dir=crop_output_dir)
        try:
            return store.save(crop, category="capture-to-ocr", region_name=contract.region_id)
        except ScreenshotStoreError as exc:
            raise SuppliedImageOcrError(f"Could not save OCR crop for {contract.key}: {exc}") from exc

    def _unconfigured_message(self) -> str:
        status_message = self._engine_status.get("message")
        if isinstance(status_message, str) and status_message.strip():
            return status_message.strip()
        return "OCR service is not configured; choose an OCR backend or inject a fake service."


def targets_for_workflow(workflow: str) -> tuple[str, ...]:
    clean_workflow = _workflow_filter(workflow)
    if clean_workflow == "buy":
        return BUY_CAPTURE_OCR_TARGETS
    if clean_workflow == "sell":
        return SELL_CAPTURE_OCR_TARGETS
    return ALL_CAPTURE_OCR_TARGETS


def _parse_price_if_applicable(contract: OcrReadContract, raw_text: str) -> int | None:
    if contract.value_type not in {"price", "price_input", "order_row"}:
        return None
    try:
        return PriceParser().parse(raw_text)
    except PriceParseError:
        return None


def _summarize_ocr_results(results: list[OcrResult]) -> tuple[str, str | None, float | None, tuple[str, ...]]:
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


def _region_capture_mapping(region: SafeRegion) -> dict[str, int | str]:
    return {
        "name": region.region_id,
        "x": region.x,
        "y": region.y,
        "width": region.width,
        "height": region.height,
    }


def _region_bounds(region: SafeRegion) -> dict[str, int]:
    return {
        "x": region.x,
        "y": region.y,
        "width": region.width,
        "height": region.height,
    }


def _workflow_filter(value: object) -> str:
    clean = _required(value, "workflow").lower()
    if clean not in {"buy", "sell", "all"}:
        raise SuppliedImageOcrError(f"Unsupported capture-to-OCR workflow {clean!r}.")
    return clean


def _required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SuppliedImageOcrError(f"{field_name} must be a non-empty string.")
    return value.strip()
