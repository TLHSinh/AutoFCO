from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any, Callable

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.capture.region_capture import RegionCaptureError, RegionCaptureService
from fc_auto.capture.screen_capture_service import ScreenCaptureService
from fc_auto.capture.screenshot_store import ScreenshotStore, ScreenshotStoreError
from fc_auto.domain.errors import OcrReadError, PriceParseError, SuppliedImageOcrError
from fc_auto.ocr.ocr_preprocessing import OcrPreprocessor, normalize_preprocessing_mode
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.ocr.ocr_service import OcrService
from fc_auto.ocr.price_parser import PriceParser
from fc_auto.window.fixed_coordinate_profile import (
    FixedCoordinateProfile,
    ResolvedFixedRegion,
    WindowNormalizationProfile,
)
from fc_auto.window.dpi_awareness import (
    DpiAwarenessResult,
    DpiAwarenessService,
    DpiWindowDiagnostics,
    normalize_coordinate_mode,
)
from fc_auto.window.game_window import GameWindowCandidate, GameWindowError, GameWindowSearchQuery
from fc_auto.window.game_window_finder import GameWindowFinder
from fc_auto.window.window_normalizer import WindowNormalizer
from fc_auto.window.window_provider import WindowProvider, WindowsWindowProvider


DEFAULT_FIXED_PROFILE_PATH = Path("configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json")
FAVORITE_FIXED_TARGETS = (
    "favorite.player_rows_area",
    "favorite.buy_open_button",
    "favorite.sell_open_button",
)
BUY_FIXED_TARGETS = ("buy.max_price", "buy.price_input", "buy.order_table_last_row", "buy.order_table")
SELL_FIXED_TARGETS = ("sell.min_price", "sell.price_input", "sell.order_table_first_row", "sell.order_table")
BUY_CALIBRATION_TARGETS = BUY_FIXED_TARGETS[:3]
SELL_CALIBRATION_TARGETS = SELL_FIXED_TARGETS[:3]
ALL_FIXED_TARGETS = FAVORITE_FIXED_TARGETS + BUY_FIXED_TARGETS + SELL_FIXED_TARGETS
PRICE_TARGETS = {
    "buy.max_price",
    "buy.price_input",
    "sell.min_price",
    "sell.price_input",
}
DIRECT_ORDER_ROW_TARGETS = {"buy.order_table_last_row", "sell.order_table_first_row"}
SUPPORTED_EXPECTED_OCR_TYPES = (
    "price_b_suffix",
    "price_full_numeric",
    "quantity",
    "buy_direct_order_row",
    "sell_direct_order_row",
    "raw_text",
)
DEFAULT_TESSERACT_CONFIG_ID = "default"
_COMPACT_SUFFIX_PRICE_RE = re.compile(
    r"^(?P<number>\d{1,3}(?:,\d{3})+|\d{1,3}(?:\.\d{1,2})?)(?P<unit>[BM])$",
    re.IGNORECASE,
)
_FULL_NUMERIC_PRICE_RE = re.compile(r"^\d{1,3}(?:,\d{3})+$")
_QUANTITY_RE = re.compile(r"^[1-9]\d*$")
_BUY_ORDER_ROW_RE = re.compile(
    r"^(?P<price>(?:\d{1,3}(?:,\d{3})+|\d{1,3}(?:\.\d{1,2})?)[BM])"
    r"\s+(?P<quantity>[1-9]\d*)$",
    re.IGNORECASE,
)
_SELL_ORDER_ROW_RE = re.compile(
    r"^(?P<quantity>[1-9]\d*)\s+"
    r"(?P<price>(?:\d{1,3}(?:,\d{3})+|\d{1,3}(?:\.\d{1,2})?)[BM])$",
    re.IGNORECASE,
)
_PLACEHOLDERS = {"", "-", "\u2013"}


@dataclass(frozen=True, slots=True)
class OcrCandidateConfig:
    config_id: str
    expected_type: str
    tesseract_config: str
    psm: int | None = None
    description: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "config_id", _required_text(self.config_id, "config_id"))
        expected_type = _required_text(self.expected_type, "expected_type")
        if expected_type not in SUPPORTED_EXPECTED_OCR_TYPES:
            raise SuppliedImageOcrError(f"Unsupported OCR expected type {expected_type!r}.")
        object.__setattr__(self, "expected_type", expected_type)
        if not isinstance(self.tesseract_config, str):
            raise SuppliedImageOcrError("Tesseract config must be a string.")
        if self.psm is not None and (not isinstance(self.psm, int) or isinstance(self.psm, bool) or self.psm < 1):
            raise SuppliedImageOcrError("Tesseract PSM must be a positive integer when supplied.")
        if self.description:
            object.__setattr__(self, "description", self.description.strip())

    def to_dict(self) -> dict[str, Any]:
        return {
            "config_id": self.config_id,
            "expected_type": self.expected_type,
            "tesseract_config": self.tesseract_config,
            "psm": self.psm,
            "description": self.description,
        }


@dataclass(frozen=True, slots=True)
class OcrCandidateResult:
    target_id: str
    preprocess_mode: str
    tesseract_config_id: str
    raw_text: str
    cleaned_text: str
    confidence: float | None
    parse_status: str
    parsed_type: str
    parsed_values: dict[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    score: int = 0
    parse_source: str = "not_parsed"
    crop_path: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _required_text(self.target_id, "target_id"))
        object.__setattr__(self, "preprocess_mode", _required_text(self.preprocess_mode, "preprocess_mode"))
        object.__setattr__(self, "tesseract_config_id", _required_text(self.tesseract_config_id, "tesseract_config_id"))
        if not isinstance(self.raw_text, str) or not isinstance(self.cleaned_text, str):
            raise SuppliedImageOcrError("OCR candidate text values must be strings.")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise SuppliedImageOcrError("OCR candidate confidence must be between 0.0 and 1.0.")
        object.__setattr__(self, "parse_status", _required_text(self.parse_status, "parse_status"))
        object.__setattr__(self, "parsed_type", _required_text(self.parsed_type, "parsed_type"))
        object.__setattr__(self, "parsed_values", deepcopy(self.parsed_values))
        object.__setattr__(self, "warnings", tuple(str(item) for item in self.warnings if item))
        if self.parse_source not in {"direct", "split_fallback", "not_parsed"}:
            raise SuppliedImageOcrError("OCR candidate parse_source is invalid.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def parsed(self) -> bool:
        return self.parse_status == "parsed"

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "preprocess_mode": self.preprocess_mode,
            "tesseract_config_id": self.tesseract_config_id,
            "raw_text": self.raw_text,
            "cleaned_text": self.cleaned_text,
            "confidence": self.confidence,
            "parse_status": self.parse_status,
            "parsed_type": self.parsed_type,
            "parsed_values": deepcopy(self.parsed_values),
            "warnings": list(self.warnings),
            "score": self.score,
            "parse_source": self.parse_source,
            "crop_path": self.crop_path,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class ParsedCalibrationPrice:
    raw_text: str
    cleaned_text: str
    price_type: str
    base_value: int
    b_value: int | None = None
    unit: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_text": self.raw_text,
            "cleaned_text": self.cleaned_text,
            "price_type": self.price_type,
            "b_value": self.b_value,
            "unit": self.unit,
            "base_value": self.base_value,
        }


@dataclass(frozen=True, slots=True)
class DirectOrderRowParseResult:
    target_id: str
    raw_text: str
    cleaned_text: str
    valid: bool
    status: str
    message: str
    order_price_raw: str | None = None
    order_price_b_value: int | None = None
    order_price_base_value: int | None = None
    order_quantity_raw: str | None = None
    order_quantity_value: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "raw_text": self.raw_text,
            "cleaned_text": self.cleaned_text,
            "valid": self.valid,
            "status": self.status,
            "message": self.message,
            "order_price_raw": self.order_price_raw,
            "order_price_b_value": self.order_price_b_value,
            "order_price_base_value": self.order_price_base_value,
            "order_quantity_raw": self.order_quantity_raw,
            "order_quantity_value": self.order_quantity_value,
        }


@dataclass(frozen=True, slots=True)
class _CompositePreprocessingResult:
    mode: str
    frame: ImageFrame
    steps: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "steps": [deepcopy(step) for step in self.steps],
            "output_width": self.frame.width,
            "output_height": self.frame.height,
            "in_memory_only": True,
        }


@dataclass(frozen=True, slots=True)
class FixedCoordinateOcrReadResult:
    target_id: str
    legacy_id: str | None
    raw_text: str
    normalized_text: str | None
    parsed_price: int | None
    confidence: float | None
    success: bool
    message: str
    resolved_region: dict[str, Any]
    crop_saved_path: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    crop_frame: ImageFrame | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _required_text(self.target_id, "target_id"))
        if self.legacy_id is not None:
            object.__setattr__(self, "legacy_id", _required_text(self.legacy_id, "legacy_id"))
        if not isinstance(self.raw_text, str):
            raise SuppliedImageOcrError("Fixed-coordinate OCR raw text must be a string.")
        if self.normalized_text is not None and not isinstance(self.normalized_text, str):
            raise SuppliedImageOcrError("Fixed-coordinate OCR normalized text must be a string when provided.")
        if self.parsed_price is not None and (
            not isinstance(self.parsed_price, int) or isinstance(self.parsed_price, bool) or self.parsed_price < 0
        ):
            raise SuppliedImageOcrError("Fixed-coordinate OCR parsed price must be a non-negative integer.")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise SuppliedImageOcrError("Fixed-coordinate OCR confidence must be between 0.0 and 1.0.")
        if not isinstance(self.success, bool):
            raise SuppliedImageOcrError("Fixed-coordinate OCR success must be a boolean.")
        object.__setattr__(self, "message", _required_text(self.message, "message"))
        object.__setattr__(self, "resolved_region", deepcopy(self.resolved_region))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "legacy_id": self.legacy_id,
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "parsed_price": self.parsed_price,
            "confidence": self.confidence,
            "success": self.success,
            "message": self.message,
            "resolved_region": deepcopy(self.resolved_region),
            "crop_saved_path": self.crop_saved_path,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class FixedCropQaResult:
    target_id: str
    local_region: dict[str, int]
    screen_region: dict[str, int]
    valid: bool
    coordinate_mode: str = "logical"
    dpi_scale: float = 1.0
    raw_client_size: dict[str, int] = field(default_factory=dict)
    estimated_physical_client_size: dict[str, int] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    crop_saved_path: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _required_text(self.target_id, "target_id"))
        object.__setattr__(self, "local_region", deepcopy(self.local_region))
        object.__setattr__(self, "screen_region", deepcopy(self.screen_region))
        if not isinstance(self.valid, bool):
            raise SuppliedImageOcrError("Fixed crop QA validity must be a boolean.")
        object.__setattr__(self, "coordinate_mode", normalize_coordinate_mode(self.coordinate_mode))
        if self.dpi_scale <= 0:
            raise SuppliedImageOcrError("Fixed crop QA DPI scale must be positive.")
        object.__setattr__(self, "raw_client_size", deepcopy(self.raw_client_size))
        object.__setattr__(self, "estimated_physical_client_size", deepcopy(self.estimated_physical_client_size))
        object.__setattr__(self, "warnings", tuple(str(item) for item in self.warnings))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "local_region": deepcopy(self.local_region),
            "screen_region": deepcopy(self.screen_region),
            "valid": self.valid,
            "coordinate_mode": self.coordinate_mode,
            "dpi_scale": self.dpi_scale,
            "raw_client_size": deepcopy(self.raw_client_size),
            "estimated_physical_client_size": deepcopy(self.estimated_physical_client_size),
            "warnings": list(self.warnings),
            "crop_saved_path": self.crop_saved_path,
        }


@dataclass(frozen=True, slots=True)
class FixedOcrCalibrationTargetResult:
    target_id: str
    local_region: dict[str, int]
    screen_or_capture_region: dict[str, int]
    coordinate_mode: str
    preprocess_mode: str
    raw_text: str
    cleaned_text: str
    parsed_status: str
    parsed_type: str
    parsed_values: dict[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    crop_path: str | None = None
    confidence: float | None = None
    tesseract_config_id: str | None = None
    parse_source: str = "not_parsed"
    candidates: tuple[OcrCandidateResult, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _required_text(self.target_id, "target_id"))
        object.__setattr__(self, "local_region", deepcopy(self.local_region))
        object.__setattr__(self, "screen_or_capture_region", deepcopy(self.screen_or_capture_region))
        object.__setattr__(self, "coordinate_mode", normalize_coordinate_mode(self.coordinate_mode))
        object.__setattr__(self, "preprocess_mode", _required_text(self.preprocess_mode, "preprocess_mode"))
        object.__setattr__(self, "parsed_status", _required_text(self.parsed_status, "parsed_status"))
        object.__setattr__(self, "parsed_type", _required_text(self.parsed_type, "parsed_type"))
        object.__setattr__(self, "parsed_values", deepcopy(self.parsed_values))
        object.__setattr__(self, "warnings", tuple(str(item) for item in self.warnings if item))
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise SuppliedImageOcrError("Calibration target confidence must be between 0.0 and 1.0.")
        if self.tesseract_config_id is not None:
            object.__setattr__(self, "tesseract_config_id", _required_text(self.tesseract_config_id, "tesseract_config_id"))
        if self.parse_source not in {"direct", "split_fallback", "not_parsed"}:
            raise SuppliedImageOcrError("Calibration target parse_source is invalid.")
        object.__setattr__(self, "candidates", tuple(self.candidates))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "local_region": deepcopy(self.local_region),
            "screen_or_capture_region": deepcopy(self.screen_or_capture_region),
            "coordinate_mode": self.coordinate_mode,
            "preprocess_mode": self.preprocess_mode,
            "raw_text": self.raw_text,
            "cleaned_text": self.cleaned_text,
            "parsed_status": self.parsed_status,
            "parsed_type": self.parsed_type,
            "parsed_values": deepcopy(self.parsed_values),
            "warnings": list(self.warnings),
            "crop_path": self.crop_path,
            "confidence": self.confidence,
            "tesseract_config_id": self.tesseract_config_id,
            "parse_source": self.parse_source,
            "candidates": [candidate.to_dict() for candidate in self.candidates],
        }


@dataclass(frozen=True, slots=True)
class FixedCoordinateOcrReport:
    workflow: str
    success: bool
    profile_id: str
    results: tuple[FixedCoordinateOcrReadResult, ...]
    resolved_regions: tuple[ResolvedFixedRegion, ...]
    crop_qa: tuple[FixedCropQaResult, ...] = ()
    calibration_results: tuple[FixedOcrCalibrationTargetResult, ...] = ()
    calibration_summary: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "workflow", workflow_filter(self.workflow))
        if not isinstance(self.success, bool):
            raise SuppliedImageOcrError("Fixed-coordinate OCR report success must be a boolean.")
        object.__setattr__(self, "profile_id", _required_text(self.profile_id, "profile_id"))
        object.__setattr__(self, "results", tuple(self.results))
        object.__setattr__(self, "resolved_regions", tuple(self.resolved_regions))
        object.__setattr__(self, "crop_qa", tuple(self.crop_qa))
        object.__setattr__(self, "calibration_results", tuple(self.calibration_results))
        object.__setattr__(self, "calibration_summary", deepcopy(self.calibration_summary))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow": self.workflow,
            "success": self.success,
            "profile_id": self.profile_id,
            "results": [result.to_dict() for result in self.results],
            "resolved_regions": [region.to_dict() for region in self.resolved_regions],
            "crop_qa": [item.to_dict() for item in self.crop_qa],
            "calibration_results": [item.to_dict() for item in self.calibration_results],
            "calibration_summary": deepcopy(self.calibration_summary),
            "created_at": self.created_at.isoformat(),
            "metadata": deepcopy(self.metadata),
        }


class FixedCoordinateOcrService:
    def __init__(
        self,
        *,
        profile: FixedCoordinateProfile | None = None,
        fixed_profile_path: Path | str = DEFAULT_FIXED_PROFILE_PATH,
        screen_capture_service: ScreenCaptureService | None = None,
        region_capture_service: RegionCaptureService | None = None,
        ocr_service: OcrService | None = None,
        ocr_service_factory: Callable[[str], OcrService | None] | None = None,
        window_provider: WindowProvider | None = None,
        screenshot_store: ScreenshotStore | None = None,
        selected_engine: str = "none",
        engine_status: dict[str, Any] | None = None,
        preprocessing_mode: str = "none",
        preprocessor: OcrPreprocessor | None = None,
        coordinate_mode: str | None = None,
        dpi_awareness_service: DpiAwarenessService | None = None,
        dpi_awareness_result: DpiAwarenessResult | None = None,
        physical_capture_compatible: bool = False,
        approved_client_width: int | None = None,
        approved_client_height: int | None = None,
    ) -> None:
        self._profile = profile
        self._fixed_profile_path = Path(fixed_profile_path)
        self._screen_capture_service = screen_capture_service or ScreenCaptureService()
        self._region_capture_service = region_capture_service or RegionCaptureService(
            screen_capture_service=self._screen_capture_service
        )
        self._ocr_service = ocr_service
        self._ocr_service_factory = ocr_service_factory
        self._window_provider = window_provider or WindowsWindowProvider()
        self._screenshot_store = screenshot_store
        self._selected_engine = selected_engine
        self._engine_status = deepcopy(engine_status or {})
        self._preprocessing_mode = _normalize_requested_preprocessing(preprocessing_mode)
        self._preprocessor = preprocessor or OcrPreprocessor()
        self._coordinate_mode = normalize_coordinate_mode(coordinate_mode or "physical")
        self._dpi_awareness_service = dpi_awareness_service or DpiAwarenessService()
        self._dpi_awareness_result = dpi_awareness_result
        self._physical_capture_compatible = physical_capture_compatible
        self._approved_client_width = approved_client_width
        self._approved_client_height = approved_client_height

    @property
    def profile(self) -> FixedCoordinateProfile:
        if self._profile is None:
            self._profile = FixedCoordinateProfile.load_from_path(self._fixed_profile_path)
        expected_width = self._approved_client_width or 1920
        expected_height = self._approved_client_height or 1080
        self._profile.validate_fixed_client_profile(expected_width=expected_width, expected_height=expected_height)
        self._profile.validate_coordinate_mode(self._coordinate_mode)
        return self._profile

    def resolve_targets(
        self,
        target_ids: tuple[str, ...] | list[str],
        *,
        window: GameWindowCandidate,
        tolerance_px: int = 0,
        dpi_diagnostics: DpiWindowDiagnostics | None = None,
    ) -> tuple[ResolvedFixedRegion, ...]:
        diagnostics = dpi_diagnostics or self._inspect_window_dpi(window, tolerance_px=tolerance_px)
        size = diagnostics.effective_client_size
        origin = diagnostics.effective_client_origin
        resolved_regions: list[ResolvedFixedRegion] = []
        for target_id in target_ids:
            resolved = self.profile.resolve_region(
                target_id,
                live_client_width=size["width"],
                live_client_height=size["height"],
                client_origin_x=origin["x"],
                client_origin_y=origin["y"],
                tolerance_px=tolerance_px,
                coordinate_mode=self._coordinate_mode,
            )
            resolved_regions.append(replace(
                resolved,
                metadata={
                    **deepcopy(resolved.metadata or {}),
                    "dpi": diagnostics.to_dict(),
                },
            ))
        return tuple(resolved_regions)

    def capture_workflow(
        self,
        workflow: str,
        *,
        title_contains: str = "FC ONLINE",
        verify_window: bool = True,
        normalize_window: bool = False,
        desired_client_width: int = 1920,
        desired_client_height: int = 1080,
        desired_window_left: int = 0,
        desired_window_top: int = 0,
        tolerance_px: int = 5,
        preprocessing_mode: str | None = None,
        save_crops: bool = False,
        crop_output_dir: Path | str = Path("exports/captures"),
        robust_ocr: bool = False,
        compare_ocr_configs: bool = False,
        use_split_row_fallback: bool = False,
        save_debug_candidates: bool = False,
        debug_candidates_output_dir: Path | str = Path("exports/diagnostics"),
        max_candidates_per_target: int | None = None,
    ) -> FixedCoordinateOcrReport:
        clean_workflow = workflow_filter(workflow)
        return self.capture_targets(
            targets_for_workflow(clean_workflow),
            workflow=clean_workflow,
            title_contains=title_contains,
            verify_window=verify_window,
            normalize_window=normalize_window,
            desired_client_width=desired_client_width,
            desired_client_height=desired_client_height,
            desired_window_left=desired_window_left,
            desired_window_top=desired_window_top,
            tolerance_px=tolerance_px,
            preprocessing_mode=preprocessing_mode,
            save_crops=save_crops,
            crop_output_dir=crop_output_dir,
            robust_ocr=robust_ocr,
            compare_ocr_configs=compare_ocr_configs,
            use_split_row_fallback=use_split_row_fallback,
            save_debug_candidates=save_debug_candidates,
            debug_candidates_output_dir=debug_candidates_output_dir,
            max_candidates_per_target=max_candidates_per_target,
        )

    def capture_targets(
        self,
        target_ids: tuple[str, ...] | list[str],
        *,
        workflow: str = "all",
        title_contains: str = "FC ONLINE",
        verify_window: bool = True,
        normalize_window: bool = False,
        desired_client_width: int = 1920,
        desired_client_height: int = 1080,
        desired_window_left: int = 0,
        desired_window_top: int = 0,
        tolerance_px: int = 5,
        preprocessing_mode: str | None = None,
        save_crops: bool = False,
        crop_output_dir: Path | str = Path("exports/captures"),
        robust_ocr: bool = False,
        compare_ocr_configs: bool = False,
        use_split_row_fallback: bool = False,
        save_debug_candidates: bool = False,
        debug_candidates_output_dir: Path | str = Path("exports/diagnostics"),
        max_candidates_per_target: int | None = None,
    ) -> FixedCoordinateOcrReport:
        targets = tuple(target_ids)
        if not targets:
            raise SuppliedImageOcrError("At least one fixed-coordinate OCR target is required.")
        if not verify_window and not normalize_window:
            raise SuppliedImageOcrError("Live fixed-coordinate OCR requires --verify-window or --normalize-window.")
        requested_mode = _normalize_requested_preprocessing(preprocessing_mode or self._preprocessing_mode)
        if max_candidates_per_target is not None and max_candidates_per_target < 1:
            raise SuppliedImageOcrError("max_candidates_per_target must be positive when supplied.")
        window, dpi_diagnostics, window_metadata = self._ready_window(
            title_contains=title_contains,
            normalize_window=normalize_window,
            desired_client_width=desired_client_width,
            desired_client_height=desired_client_height,
            desired_window_left=desired_window_left,
            desired_window_top=desired_window_top,
            tolerance_px=tolerance_px,
        )
        resolved_regions = self.resolve_targets(
            targets,
            window=window,
            tolerance_px=tolerance_px,
            dpi_diagnostics=dpi_diagnostics,
        )
        source_frame = self._capture_source_frame()
        results = tuple(
            self._read_resolved_region(
                source_frame,
                resolved,
                preprocessing_mode=self._preprocessing_for_target(resolved.target_id, requested_mode),
                save_crops=save_crops,
                crop_output_dir=Path(crop_output_dir),
                robust_ocr=robust_ocr or compare_ocr_configs,
                compare_ocr_configs=compare_ocr_configs,
                use_split_row_fallback=use_split_row_fallback,
                save_debug_candidates=save_debug_candidates,
                debug_candidates_output_dir=Path(debug_candidates_output_dir),
                max_candidates_per_target=max_candidates_per_target,
            )
            for resolved in resolved_regions
        )
        calibration_results = tuple(
            _calibration_result_from_read(result)
            for result in results
        )
        return FixedCoordinateOcrReport(
            workflow=workflow,
            success=all(result.success for result in results),
            profile_id=self.profile.profile_id,
            results=results,
            resolved_regions=resolved_regions,
            crop_qa=tuple(
                FixedCropQaResult(
                    target_id=resolved.target_id,
                    local_region=resolved.live_client_region,
                    screen_region=resolved.screen_region,
                    valid=resolved.valid,
                    coordinate_mode=self._coordinate_mode,
                    dpi_scale=dpi_diagnostics.dpi_scale,
                    raw_client_size=dpi_diagnostics.raw_client_size,
                    estimated_physical_client_size=dpi_diagnostics.estimated_physical_client_size,
                    warnings=resolved.warnings,
                    crop_saved_path=result.crop_saved_path,
                )
                for resolved, result in zip(resolved_regions, results)
            ),
            calibration_results=calibration_results,
            calibration_summary=build_ocr_calibration_summary(workflow, calibration_results),
            metadata={
                "fixed_coordinate_ocr": True,
                "coordinate_scaling": "none",
                "coordinate_mode": self._coordinate_mode,
                "dpi": dpi_diagnostics.to_dict(),
                "dpi_awareness": self._dpi_awareness_result.to_dict() if self._dpi_awareness_result else None,
                "profile_client_size": {
                    "width": self.profile.reference_client_width,
                    "height": self.profile.reference_client_height,
                },
                "live_capture_requested": True,
                "verify_window": verify_window,
                "normalize_window": normalize_window,
                "selected_engine": self._selected_engine,
                "engine_status": deepcopy(self._engine_status),
                "preprocessing_mode": requested_mode,
                "save_crops": save_crops,
                "robust_ocr": robust_ocr,
                "compare_ocr_configs": compare_ocr_configs,
                "use_split_row_fallback": use_split_row_fallback,
                "save_debug_candidates": save_debug_candidates,
                "window": window.to_dict(),
                **window_metadata,
            },
        )

    def capture_target_crop(
        self,
        target_id: str,
        *,
        workflow: str = "buy",
        title_contains: str = "FC ONLINE",
        verify_window: bool = True,
        tolerance_px: int = 5,
    ) -> ImageFrame:
        if not verify_window:
            raise SuppliedImageOcrError("Live fixed-coordinate crop capture requires --verify-window.")
        clean_workflow = workflow_filter(workflow)
        window, dpi_diagnostics, window_metadata = self._ready_window(
            title_contains=title_contains,
            normalize_window=False,
            desired_client_width=self.profile.reference_client_width,
            desired_client_height=self.profile.reference_client_height,
            desired_window_left=0,
            desired_window_top=0,
            tolerance_px=tolerance_px,
        )
        resolved = self.resolve_targets(
            (target_id,),
            window=window,
            tolerance_px=tolerance_px,
            dpi_diagnostics=dpi_diagnostics,
        )[0]
        crop = self._crop_region(self._capture_source_frame(), resolved)
        crop.metadata.update(
            {
                "fixed_coordinate_crop_only": True,
                "workflow": clean_workflow,
                "target_id": target_id,
                "resolved_region": resolved.to_dict(),
                "coordinate_mode": self._coordinate_mode,
                "dpi": dpi_diagnostics.to_dict(),
                **window_metadata,
            }
        )
        return crop

    def _preprocessing_for_target(self, target_id: str, requested_mode: str) -> str:
        if requested_mode != "from-profile":
            return normalize_preprocessing_mode(requested_mode)
        hint = self.profile.preprocess_hints.get(target_id, "none")
        if hint == "grayscale_scale_3x":
            return hint
        return normalize_preprocessing_mode(hint)

    def _ready_window(
        self,
        *,
        title_contains: str,
        normalize_window: bool,
        desired_client_width: int,
        desired_client_height: int,
        desired_window_left: int,
        desired_window_top: int,
        tolerance_px: int,
    ) -> tuple[GameWindowCandidate, DpiWindowDiagnostics, dict[str, Any]]:
        query = GameWindowSearchQuery(title_contains=(title_contains,))
        if normalize_window:
            normalization_profile = WindowNormalizationProfile(
                profile_id=f"{self.profile.profile_id}_normalization",
                desired_client_width=desired_client_width,
                desired_client_height=desired_client_height,
                desired_window_left=desired_window_left,
                desired_window_top=desired_window_top,
                tolerance_px=tolerance_px,
            )
            result = WindowNormalizer(self._window_provider).normalize(query, normalization_profile)
            if not result.ready or result.after is None:
                raise SuppliedImageOcrError(f"Window normalization failed: {result.message}")
            diagnostics = self._inspect_window_dpi(result.after.candidate, tolerance_px=tolerance_px)
            return (
                result.after.candidate,
                diagnostics,
                {"window_normalization": result.to_dict(), "window_verified": True},
            )

        search_result = GameWindowFinder(self._window_provider).find(query)
        if search_result.selected is None:
            raise SuppliedImageOcrError(f"Window verification failed: {search_result.message}")
        candidate = search_result.selected
        if not candidate.visible:
            raise SuppliedImageOcrError("Window verification failed: selected FC Online window is not visible.")
        if candidate.minimized:
            raise SuppliedImageOcrError("Window verification failed: selected FC Online window is minimized.")
        diagnostics = self._inspect_window_dpi(candidate, tolerance_px=tolerance_px)
        return (candidate, diagnostics, {"window_search": search_result.to_dict(), "window_verified": True})

    def _inspect_window_dpi(
        self,
        candidate: GameWindowCandidate,
        *,
        tolerance_px: int,
    ) -> DpiWindowDiagnostics:
        diagnostics = self._dpi_awareness_service.inspect_window(
            hwnd=candidate.hwnd,
            client_width=candidate.client_bounds.width,
            client_height=candidate.client_bounds.height,
            origin_x=candidate.client_bounds.origin_x,
            origin_y=candidate.client_bounds.origin_y,
            coordinate_mode=self._coordinate_mode,
            expected_width=self.profile.reference_client_width,
            expected_height=self.profile.reference_client_height,
            tolerance_px=tolerance_px,
            physical_capture_compatible=self._physical_capture_compatible,
        )
        if not diagnostics.profile_size_matches:
            raise SuppliedImageOcrError(
                "Window verification failed: raw and estimated physical client sizes do not match the fixed profile."
            )
        if (
            self._coordinate_mode == "physical"
            and diagnostics.geometry_space == "logical_pixels"
            and not diagnostics.physical_capture_compatible
        ):
            raise SuppliedImageOcrError(
                "Window geometry is DPI-virtualized; physical crop coordinates require an explicitly compatible "
                "physical screen-capture backend."
            )
        size = diagnostics.effective_client_size
        try:
            self.profile.validate_live_client_size(
                size["width"],
                size["height"],
                tolerance_px=tolerance_px,
            )
        except GameWindowError as exc:
            raise SuppliedImageOcrError(f"Window verification failed fixed profile check: {exc}") from exc
        return diagnostics

    def _capture_source_frame(self) -> ImageFrame:
        try:
            return self._screen_capture_service.capture_full_screen()
        except Exception as exc:
            raise SuppliedImageOcrError(f"Could not capture source frame for fixed-coordinate OCR: {exc}") from exc

    def _read_resolved_region(
        self,
        source_frame: ImageFrame,
        resolved_region: ResolvedFixedRegion,
        *,
        preprocessing_mode: str,
        save_crops: bool,
        crop_output_dir: Path,
        robust_ocr: bool,
        compare_ocr_configs: bool,
        use_split_row_fallback: bool,
        save_debug_candidates: bool,
        debug_candidates_output_dir: Path,
        max_candidates_per_target: int | None,
    ) -> FixedCoordinateOcrReadResult:
        crop = self._crop_region(source_frame, resolved_region)
        crop_saved_path = self._save_crop(crop, resolved_region, crop_output_dir) if save_crops else None
        preprocessed = self._preprocess(crop, preprocessing_mode)
        if robust_ocr:
            return self._recognize_robust(
                source_frame,
                preprocessed.frame,
                resolved_region=resolved_region,
                crop_saved_path=str(crop_saved_path) if crop_saved_path is not None else None,
                crop_frame=crop,
                crop_metadata=deepcopy(crop.metadata),
                preprocessing=preprocessed.to_dict(),
                compare_ocr_configs=compare_ocr_configs,
                use_split_row_fallback=use_split_row_fallback,
                save_debug_candidates=save_debug_candidates,
                debug_candidates_output_dir=debug_candidates_output_dir,
                max_candidates_per_target=max_candidates_per_target,
            )
        return self._recognize(
            preprocessed.frame,
            resolved_region=resolved_region,
            crop_saved_path=str(crop_saved_path) if crop_saved_path is not None else None,
            crop_frame=crop,
            crop_metadata=deepcopy(crop.metadata),
            preprocessing=preprocessed.to_dict(),
        )

    def _recognize_robust(
        self,
        source_frame: ImageFrame,
        frame: ImageFrame,
        *,
        resolved_region: ResolvedFixedRegion,
        crop_saved_path: str | None,
        crop_frame: ImageFrame,
        crop_metadata: dict[str, Any],
        preprocessing: dict[str, Any],
        compare_ocr_configs: bool,
        use_split_row_fallback: bool,
        save_debug_candidates: bool,
        debug_candidates_output_dir: Path,
        max_candidates_per_target: int | None,
    ) -> FixedCoordinateOcrReadResult:
        candidates = self._candidate_results_for_frame(
            frame,
            target_id=resolved_region.target_id,
            preprocessing=preprocessing,
            crop_saved_path=crop_saved_path,
            expanded=compare_ocr_configs,
            max_candidates=max_candidates_per_target,
        )
        best = select_best_ocr_candidate(resolved_region.target_id, candidates)
        if (
            use_split_row_fallback
            and resolved_region.target_id in DIRECT_ORDER_ROW_TARGETS
            and (best is None or not best.parsed)
        ):
            split_candidate = self._split_row_fallback_candidate(
                source_frame,
                resolved_region=resolved_region,
                preprocessing=preprocessing,
                expanded=compare_ocr_configs,
                max_candidates=max_candidates_per_target,
            )
            if split_candidate is not None:
                candidates = tuple(list(candidates) + [split_candidate])
                best = select_best_ocr_candidate(resolved_region.target_id, candidates)

        if best is None:
            best = OcrCandidateResult(
                target_id=resolved_region.target_id,
                preprocess_mode=str(preprocessing.get("mode", "none")),
                tesseract_config_id=DEFAULT_TESSERACT_CONFIG_ID,
                raw_text="",
                cleaned_text="",
                confidence=None,
                parse_status="parse_failed",
                parsed_type="unknown",
                warnings=("OCR returned no candidates.",),
                score=0,
            )

        debug_path = None
        if save_debug_candidates:
            debug_path = self._save_debug_candidates(
                resolved_region.target_id,
                candidates,
                debug_candidates_output_dir,
            )

        metadata = {
            "engine_names": tuple(
                dict.fromkeys(
                    str(candidate.metadata.get("engine_name"))
                    for candidate in candidates
                    if candidate.metadata.get("engine_name")
                )
            ),
            "parsed_status": best.parse_status,
            "parsed_type": best.parsed_type,
            "parsed_values": best.parsed_values,
            "selected_candidate": best.to_dict(),
            "ocr_candidates": [candidate.to_dict() for candidate in candidates],
            "parse_source": best.parse_source,
            "debug_candidates_path": str(debug_path) if debug_path is not None else None,
            "tesseract_config_id": best.tesseract_config_id,
            "warnings": list(best.warnings),
        }
        if not best.parsed and resolved_region.target_id in PRICE_TARGETS | DIRECT_ORDER_ROW_TARGETS:
            return self._failure_result(
                resolved_region=resolved_region,
                message=f"Robust OCR could not parse {resolved_region.target_id}.",
                raw_text=best.raw_text,
                normalized_text=best.cleaned_text or None,
                confidence=best.confidence,
                crop_saved_path=crop_saved_path,
                crop_frame=crop_frame,
                crop_metadata=crop_metadata,
                preprocessing=preprocessing,
                metadata=metadata,
            )

        parsed_price = _price_from_candidate(best)
        return FixedCoordinateOcrReadResult(
            target_id=resolved_region.target_id,
            legacy_id=resolved_region.reference_region.legacy_id,
            raw_text=best.raw_text,
            normalized_text=best.cleaned_text or None,
            parsed_price=parsed_price,
            confidence=best.confidence,
            success=True,
            message=_success_message(resolved_region.target_id),
            resolved_region=resolved_region.to_dict(),
            crop_saved_path=crop_saved_path,
            crop_frame=crop_frame,
            metadata={
                "fixed_coordinate_ocr": True,
                "selected_engine": self._selected_engine,
                "engine_status": deepcopy(self._engine_status),
                "preprocessing": deepcopy(preprocessing),
                "crop_metadata": deepcopy(crop_metadata),
                "parse_success": parsed_price is not None if resolved_region.target_id in PRICE_TARGETS else None,
                "warning": _target_warning(resolved_region.target_id),
                **metadata,
            },
        )

    def _recognize(
        self,
        frame: ImageFrame,
        *,
        resolved_region: ResolvedFixedRegion,
        crop_saved_path: str | None,
        crop_frame: ImageFrame,
        crop_metadata: dict[str, Any],
        preprocessing: dict[str, Any],
    ) -> FixedCoordinateOcrReadResult:
        if self._ocr_service is None:
            return self._failure_result(
                resolved_region=resolved_region,
                message=self._unconfigured_message(),
                crop_saved_path=crop_saved_path,
                crop_frame=crop_frame,
                crop_metadata=crop_metadata,
                preprocessing=preprocessing,
                metadata={"ocr_unavailable": True},
            )
        try:
            ocr_results = self._ocr_service.recognize(frame, region_name=resolved_region.target_id)
        except OcrReadError as exc:
            return self._failure_result(
                resolved_region=resolved_region,
                message=f"OCR service failed: {exc}",
                crop_saved_path=crop_saved_path,
                crop_frame=crop_frame,
                crop_metadata=crop_metadata,
                preprocessing=preprocessing,
                metadata={"ocr_error": type(exc).__name__},
            )
        raw_text, normalized_text, confidence, engine_names = _summarize_ocr_results(ocr_results)
        if not raw_text.strip():
            return self._failure_result(
                resolved_region=resolved_region,
                message="OCR returned no readable text.",
                raw_text=raw_text,
                normalized_text=normalized_text,
                confidence=confidence,
                crop_saved_path=crop_saved_path,
                crop_frame=crop_frame,
                crop_metadata=crop_metadata,
                preprocessing=preprocessing,
                metadata={"engine_names": engine_names},
            )

        parsed_status, parsed_type, parsed_values, parsed_price, parse_message = _parse_target_values(
            resolved_region.target_id,
            raw_text,
        )
        if resolved_region.target_id in PRICE_TARGETS | DIRECT_ORDER_ROW_TARGETS and parsed_status != "parsed":
            return self._failure_result(
                resolved_region=resolved_region,
                message=parse_message,
                raw_text=raw_text,
                normalized_text=normalized_text,
                confidence=confidence,
                crop_saved_path=crop_saved_path,
                crop_frame=crop_frame,
                crop_metadata=crop_metadata,
                preprocessing=preprocessing,
                metadata={
                    "engine_names": engine_names,
                    "parsed_status": parsed_status,
                    "parsed_type": parsed_type,
                    "parsed_values": parsed_values,
                },
            )

        return FixedCoordinateOcrReadResult(
            target_id=resolved_region.target_id,
            legacy_id=resolved_region.reference_region.legacy_id,
            raw_text=raw_text,
            normalized_text=normalized_text,
            parsed_price=parsed_price,
            confidence=confidence,
            success=True,
            message=_success_message(resolved_region.target_id),
            resolved_region=resolved_region.to_dict(),
            crop_saved_path=crop_saved_path,
            crop_frame=crop_frame,
            metadata={
                "fixed_coordinate_ocr": True,
                "selected_engine": self._selected_engine,
                "engine_status": deepcopy(self._engine_status),
                "engine_names": engine_names,
                "preprocessing": deepcopy(preprocessing),
                "crop_metadata": deepcopy(crop_metadata),
                "parse_success": parsed_price is not None if resolved_region.target_id in PRICE_TARGETS else None,
                "parsed_status": parsed_status,
                "parsed_type": parsed_type,
                "parsed_values": parsed_values,
                "warning": _target_warning(resolved_region.target_id),
            },
        )

    def _candidate_results_for_frame(
        self,
        frame: ImageFrame,
        *,
        target_id: str,
        preprocessing: dict[str, Any],
        crop_saved_path: str | None,
        expanded: bool,
        max_candidates: int | None,
    ) -> tuple[OcrCandidateResult, ...]:
        configs = tesseract_candidate_configs_for_target(target_id, expanded=expanded)
        if max_candidates is not None:
            configs = configs[:max_candidates]
        candidates: list[OcrCandidateResult] = []
        for config in configs:
            service = self._ocr_service_for_config(config.tesseract_config)
            if service is None:
                candidates.append(_unavailable_candidate(target_id, preprocessing, config, self._unconfigured_message()))
                continue
            try:
                ocr_results = service.recognize(frame, region_name=target_id)
            except OcrReadError as exc:
                candidates.append(_unavailable_candidate(target_id, preprocessing, config, f"OCR service failed: {exc}"))
                continue
            raw_text, _normalized_text, confidence, engine_names = _summarize_ocr_results(ocr_results)
            candidates.append(build_ocr_candidate_result(
                target_id=target_id,
                preprocess_mode=str(preprocessing.get("mode", "none")),
                config=config,
                raw_text=raw_text,
                confidence=confidence,
                crop_path=crop_saved_path,
                metadata={"engine_name": next(iter(engine_names), self._selected_engine)},
            ))
        return tuple(candidates)

    def _ocr_service_for_config(self, tesseract_config: str) -> OcrService | None:
        if self._ocr_service_factory is not None:
            return self._ocr_service_factory(tesseract_config)
        return self._ocr_service

    def _split_row_fallback_candidate(
        self,
        source_frame: ImageFrame,
        *,
        resolved_region: ResolvedFixedRegion,
        preprocessing: dict[str, Any],
        expanded: bool,
        max_candidates: int | None,
    ) -> OcrCandidateResult | None:
        split_regions = self._split_row_regions(resolved_region)
        if split_regions is None:
            return None
        price_region, quantity_region = split_regions
        price_candidate = self._best_split_candidate(
            source_frame,
            target_id=f"{resolved_region.target_id}.price",
            local_region=price_region,
            client_origin=resolved_region.client_origin,
            expected_type="price_b_suffix",
            preprocessing=preprocessing,
            expanded=expanded,
            max_candidates=max_candidates,
        )
        quantity_candidate = self._best_split_candidate(
            source_frame,
            target_id=f"{resolved_region.target_id}.quantity",
            local_region=quantity_region,
            client_origin=resolved_region.client_origin,
            expected_type="quantity",
            preprocessing=preprocessing,
            expanded=expanded,
            max_candidates=max_candidates,
        )
        if price_candidate is None or quantity_candidate is None:
            return None
        if not price_candidate.parsed or not quantity_candidate.parsed:
            return None
        price_raw = price_candidate.cleaned_text
        quantity_raw = quantity_candidate.cleaned_text
        row_text = (
            f"{price_raw} {quantity_raw}"
            if resolved_region.target_id == "buy.order_table_last_row"
            else f"{quantity_raw} {price_raw}"
        )
        status, parsed_type, parsed_values, _parsed_price, message = _parse_target_values(
            resolved_region.target_id,
            row_text,
        )
        if status != "parsed":
            return OcrCandidateResult(
                target_id=resolved_region.target_id,
                preprocess_mode=str(preprocessing.get("mode", "none")),
                tesseract_config_id="split_fallback",
                raw_text=row_text,
                cleaned_text=row_text,
                confidence=_average_confidence(price_candidate.confidence, quantity_candidate.confidence),
                parse_status=status,
                parsed_type=parsed_type,
                parsed_values=parsed_values,
                warnings=(message,),
                score=0,
                parse_source="split_fallback",
                metadata={
                    "price_candidate": price_candidate.to_dict(),
                    "quantity_candidate": quantity_candidate.to_dict(),
                },
            )
        return score_ocr_candidate(OcrCandidateResult(
            target_id=resolved_region.target_id,
            preprocess_mode=str(preprocessing.get("mode", "none")),
            tesseract_config_id="split_fallback",
            raw_text=row_text,
            cleaned_text=row_text,
            confidence=_average_confidence(price_candidate.confidence, quantity_candidate.confidence),
            parse_status=status,
            parsed_type=parsed_type,
            parsed_values=parsed_values,
            warnings=("Direct row OCR failed; split row fallback parsed price and quantity.",),
            parse_source="split_fallback",
            metadata={
                "price_candidate": price_candidate.to_dict(),
                "quantity_candidate": quantity_candidate.to_dict(),
            },
        ))

    def _best_split_candidate(
        self,
        source_frame: ImageFrame,
        *,
        target_id: str,
        local_region: dict[str, int],
        client_origin: dict[str, int],
        expected_type: str,
        preprocessing: dict[str, Any],
        expanded: bool,
        max_candidates: int | None,
    ) -> OcrCandidateResult | None:
        screen_region = {
            "x": client_origin["x"] + local_region["x"],
            "y": client_origin["y"] + local_region["y"],
            "width": local_region["width"],
            "height": local_region["height"],
        }
        try:
            crop = self._region_capture_service.crop_frame(source_frame, {"name": target_id, **screen_region})
            preprocessed = self._preprocess(crop, str(preprocessing.get("mode", "none")))
        except Exception:
            return None
        configs = tesseract_candidate_configs_for_expected_type(expected_type, expanded=expanded)
        if max_candidates is not None:
            configs = configs[:max_candidates]
        candidates: list[OcrCandidateResult] = []
        for config in configs:
            service = self._ocr_service_for_config(config.tesseract_config)
            if service is None:
                continue
            try:
                ocr_results = service.recognize(preprocessed.frame, region_name=target_id)
            except OcrReadError:
                continue
            raw_text, _normalized_text, confidence, engine_names = _summarize_ocr_results(ocr_results)
            candidates.append(build_ocr_candidate_result(
                target_id=target_id,
                preprocess_mode=str(preprocessing.get("mode", "none")),
                config=config,
                raw_text=raw_text,
                confidence=confidence,
                crop_path=None,
                metadata={"engine_name": next(iter(engine_names), self._selected_engine), "split_region": screen_region},
            ))
        return select_best_ocr_candidate(target_id, tuple(candidates))

    def _split_row_regions(self, resolved_region: ResolvedFixedRegion) -> tuple[dict[str, int], dict[str, int]] | None:
        if resolved_region.target_id == "buy.order_table_last_row":
            contract = self.profile.table_contracts.get("buy.order_table", {})
        elif resolved_region.target_id == "sell.order_table_first_row":
            contract = self.profile.table_contracts.get("sell.order_table", {})
        else:
            return None
        price_column = contract.get("price_column")
        quantity_column = contract.get("quantity_column")
        if not isinstance(price_column, dict) or not isinstance(quantity_column, dict):
            return None
        row = resolved_region.live_client_region
        price_region = {
            "x": int(price_column["x"]),
            "y": row["y"],
            "width": int(price_column["width"]),
            "height": row["height"],
        }
        quantity_region = {
            "x": int(quantity_column["x"]),
            "y": row["y"],
            "width": int(quantity_column["width"]),
            "height": row["height"],
        }
        return (price_region, quantity_region)

    def _save_debug_candidates(
        self,
        target_id: str,
        candidates: tuple[OcrCandidateResult, ...],
        output_dir: Path,
    ) -> Path:
        if "assets" in output_dir.parts:
            raise SuppliedImageOcrError("Debug OCR candidates must not be written under assets.")
        output_dir.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", target_id)
        path = output_dir / f"{safe_name}_ocr_candidates.json"
        path.write_text(
            _json_dumps({"target_id": target_id, "candidates": [candidate.to_dict() for candidate in candidates]}),
            encoding="utf-8",
        )
        return path

    def _failure_result(
        self,
        *,
        resolved_region: ResolvedFixedRegion,
        message: str,
        raw_text: str = "",
        normalized_text: str | None = None,
        confidence: float | None = None,
        crop_saved_path: str | None,
        crop_frame: ImageFrame | None = None,
        crop_metadata: dict[str, Any],
        preprocessing: dict[str, Any],
        metadata: dict[str, Any] | None = None,
    ) -> FixedCoordinateOcrReadResult:
        return FixedCoordinateOcrReadResult(
            target_id=resolved_region.target_id,
            legacy_id=resolved_region.reference_region.legacy_id,
            raw_text=raw_text,
            normalized_text=normalized_text,
            parsed_price=None,
            confidence=confidence,
            success=False,
            message=message,
            resolved_region=resolved_region.to_dict(),
            crop_saved_path=crop_saved_path,
            crop_frame=crop_frame,
            metadata={
                "fixed_coordinate_ocr": True,
                "selected_engine": self._selected_engine,
                "engine_status": deepcopy(self._engine_status),
                "preprocessing": deepcopy(preprocessing),
                "crop_metadata": deepcopy(crop_metadata),
                "parse_success": False if resolved_region.target_id in PRICE_TARGETS else None,
                "warning": _target_warning(resolved_region.target_id),
                **deepcopy(metadata or {}),
            },
        )

    def _crop_region(self, frame: ImageFrame, resolved_region: ResolvedFixedRegion) -> ImageFrame:
        try:
            screen = resolved_region.screen_region
            return self._region_capture_service.crop_frame(
                frame,
                {
                    "name": resolved_region.target_id,
                    "x": screen["x"],
                    "y": screen["y"],
                    "width": screen["width"],
                    "height": screen["height"],
                },
            )
        except RegionCaptureError as exc:
            raise SuppliedImageOcrError(
                f"Could not crop fixed-coordinate OCR region {resolved_region.target_id!r}: {exc}"
            ) from exc

    def _preprocess(self, frame: ImageFrame, mode: str):
        try:
            if mode == "grayscale_scale_3x":
                grayscale = self._preprocessor.apply(frame, "grayscale")
                scaled = self._preprocessor.apply(grayscale.frame, "scale_3x")
                return _CompositePreprocessingResult(
                    mode=mode,
                    frame=scaled.frame,
                    steps=(grayscale.to_dict(), scaled.to_dict()),
                )
            return self._preprocessor.apply(frame, mode)
        except SuppliedImageOcrError:
            raise
        except Exception as exc:
            raise SuppliedImageOcrError(f"Could not preprocess fixed-coordinate OCR crop: {exc}") from exc

    def _save_crop(self, crop: ImageFrame, resolved_region: ResolvedFixedRegion, crop_output_dir: Path) -> Path:
        store = self._screenshot_store or ScreenshotStore(output_dir=crop_output_dir)
        try:
            return store.save(crop, category="fixed-coordinate-ocr", region_name=resolved_region.target_id)
        except ScreenshotStoreError as exc:
            raise SuppliedImageOcrError(f"Could not save OCR crop for {resolved_region.target_id}: {exc}") from exc

    def _unconfigured_message(self) -> str:
        status_message = self._engine_status.get("message")
        if isinstance(status_message, str) and status_message.strip():
            return status_message.strip()
        return "OCR service is not configured; choose an OCR backend or inject a fake service."


def targets_for_workflow(workflow: str, *, scan_table_rows: bool = False) -> tuple[str, ...]:
    clean_workflow = workflow_filter(workflow)
    if clean_workflow == "favorite":
        return FAVORITE_FIXED_TARGETS
    if clean_workflow == "buy":
        return BUY_FIXED_TARGETS
    if clean_workflow == "sell":
        return SELL_FIXED_TARGETS
    targets = FAVORITE_FIXED_TARGETS + BUY_FIXED_TARGETS + SELL_FIXED_TARGETS
    return targets


def calibration_targets_for_workflow(workflow: str) -> tuple[str, ...]:
    clean_workflow = workflow_filter(workflow)
    if clean_workflow == "favorite":
        return FAVORITE_FIXED_TARGETS
    if clean_workflow == "buy":
        return BUY_CALIBRATION_TARGETS
    if clean_workflow == "sell":
        return SELL_CALIBRATION_TARGETS
    return FAVORITE_FIXED_TARGETS + BUY_CALIBRATION_TARGETS + SELL_CALIBRATION_TARGETS


def workflow_filter(value: object) -> str:
    clean = _required_text(value, "workflow").lower()
    if clean not in {"favorite", "buy", "sell", "all"}:
        raise SuppliedImageOcrError(f"Unsupported fixed-coordinate OCR workflow {clean!r}.")
    return clean


def fake_text_by_region_for_profile(profile: FixedCoordinateProfile) -> dict[str, str]:
    text_by_region: dict[str, str] = {}
    for target_id, value in profile.expected_text_hints.items():
        if isinstance(value, str):
            text_by_region[target_id] = value
    text_by_region.update(
        {
            "favorite.sell_open_button": "Ban",
            "favorite.buy_open_button": "Mua cau thu",
            "favorite.player_rows_area": "favorite rows",
            "buy.max_price": "19,700B",
            "buy.price_input": "19,700B",
            "buy.order_table_last_row": "19,700B 1",
            "buy.order_table": "buy order table",
            "sell.min_price": "635B",
            "sell.price_input": "635B",
            "sell.order_table_first_row": "1 765B",
            "sell.order_table": "sell order table",
        }
    )
    for target_id, region in profile.regions.items():
        if region.legacy_id and target_id in text_by_region:
            text_by_region[region.legacy_id] = text_by_region[target_id]
    return text_by_region


def clean_ocr_text(raw_text: str) -> str:
    if not isinstance(raw_text, str):
        raise SuppliedImageOcrError("OCR calibration text must be a string.")
    return " ".join(raw_text.strip().split())


def is_placeholder(raw_text: str) -> bool:
    return clean_ocr_text(raw_text) in _PLACEHOLDERS


def clean_ocr_text_with_warnings(raw_text: str, *, target_id: str = "") -> tuple[str, tuple[str, ...]]:
    cleaned = clean_ocr_text(raw_text)
    warnings: list[str] = []
    normalized_dash = cleaned.replace("\u2014", "\u2013").replace("\u2012", "\u2013").replace("\u2212", "\u2013")
    if normalized_dash != cleaned:
        cleaned = normalized_dash
        warnings.append("Normalized dash variants.")
    compact_numbers = re.sub(r"(?<=[\d,.])\s+(?=[\d,.BM])", "", cleaned, flags=re.IGNORECASE)
    compact_numbers = re.sub(r"(?<=[\d,.])\s+(?=[BM]\b)", "", compact_numbers, flags=re.IGNORECASE)
    if compact_numbers != cleaned:
        candidate_status, _candidate_type, _values, _price, _message = _parse_target_values(target_id, compact_numbers)
        if candidate_status == "parsed" or target_id.endswith(".price") or target_id.endswith(".quantity"):
            cleaned = compact_numbers
            warnings.append("Removed unexpected spaces inside a numeric OCR value.")
    stripped_quotes = cleaned.strip("'\"`")
    if stripped_quotes != cleaned:
        candidate_status, _candidate_type, _values, _price, _message = _parse_target_values(target_id, stripped_quotes)
        if candidate_status == "parsed":
            cleaned = stripped_quotes
            warnings.append("Removed OCR quote artifacts after parser validation.")
    return cleaned, tuple(warnings)


def expected_ocr_types_for_target(target_id: str) -> tuple[str, ...]:
    if target_id in {"buy.max_price", "sell.min_price"}:
        return ("price_b_suffix",)
    if target_id in {"buy.price_input", "sell.price_input"}:
        return ("price_full_numeric", "price_b_suffix")
    if target_id == "buy.order_table_last_row":
        return ("buy_direct_order_row",)
    if target_id == "sell.order_table_first_row":
        return ("sell_direct_order_row",)
    if target_id.endswith(".price"):
        return ("price_b_suffix",)
    if target_id.endswith(".quantity"):
        return ("quantity",)
    return ("raw_text",)


def tesseract_candidate_configs_for_target(target_id: str, *, expanded: bool = False) -> tuple[OcrCandidateConfig, ...]:
    configs: list[OcrCandidateConfig] = []
    seen: set[str] = set()
    for expected_type in expected_ocr_types_for_target(target_id):
        for config in tesseract_candidate_configs_for_expected_type(expected_type, expanded=expanded):
            if config.config_id not in seen:
                seen.add(config.config_id)
                configs.append(config)
    return tuple(configs) or (OcrCandidateConfig("raw_default", "raw_text", "", None, "Default raw OCR."),)


def tesseract_candidate_configs_for_expected_type(
    expected_type: str,
    *,
    expanded: bool = False,
) -> tuple[OcrCandidateConfig, ...]:
    expected = _required_text(expected_type, "expected_type")
    psm_values = (7,)
    if expanded:
        psm_values = (7, 6, 8, 13)
    whitelist_by_type = {
        "price_b_suffix": "0123456789,.BM",
        "price_full_numeric": "0123456789,",
        "quantity": "0123456789",
        "buy_direct_order_row": "0123456789,.BM",
        "sell_direct_order_row": "0123456789,.BM",
        "raw_text": "",
    }
    if expected not in whitelist_by_type:
        raise SuppliedImageOcrError(f"Unsupported expected OCR type {expected!r}.")
    configs: list[OcrCandidateConfig] = []
    for psm in psm_values:
        whitelist = whitelist_by_type[expected]
        config = f"--psm {psm}"
        if whitelist:
            config = f"{config} -c tessedit_char_whitelist={whitelist}"
        configs.append(OcrCandidateConfig(
            config_id=f"{expected}_psm{psm}",
            expected_type=expected,
            tesseract_config=config,
            psm=psm,
            description=f"{expected} with Tesseract PSM {psm}.",
        ))
    return tuple(configs)


def build_ocr_candidate_result(
    *,
    target_id: str,
    preprocess_mode: str,
    config: OcrCandidateConfig,
    raw_text: str,
    confidence: float | None,
    crop_path: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> OcrCandidateResult:
    cleaned, cleanup_warnings = clean_ocr_text_with_warnings(raw_text, target_id=target_id)
    parsed_status, parsed_type, parsed_values, _parsed_price, parse_message = _parse_target_values(target_id, cleaned)
    warnings = list(cleanup_warnings)
    if parsed_status != "parsed" and parse_message:
        warnings.append(parse_message)
    return score_ocr_candidate(OcrCandidateResult(
        target_id=target_id,
        preprocess_mode=preprocess_mode,
        tesseract_config_id=config.config_id,
        raw_text=raw_text,
        cleaned_text=cleaned,
        confidence=confidence,
        parse_status=parsed_status,
        parsed_type=parsed_type,
        parsed_values=parsed_values,
        warnings=tuple(warnings),
        parse_source="direct" if parsed_status == "parsed" else "not_parsed",
        crop_path=crop_path,
        metadata={"tesseract_config": config.to_dict(), **deepcopy(metadata or {})},
    ))


def score_ocr_candidate(candidate: OcrCandidateResult) -> OcrCandidateResult:
    accepted = expected_ocr_types_for_target(candidate.target_id)
    parsed_type = candidate.parsed_type.removeprefix("price_")
    score = 0
    if candidate.parsed:
        score += 10_000
    compact_suffix_accepted = (
        parsed_type in {"b_suffix", "m_suffix"} and "price_b_suffix" in accepted
    )
    if candidate.parsed and (
        candidate.parsed_type in accepted or parsed_type in accepted or compact_suffix_accepted
    ):
        score += 5_000
    elif candidate.parsed:
        score += 2_000
    if candidate.parse_source == "split_fallback":
        score += 1_500
    if candidate.confidence is not None:
        score += int(candidate.confidence * 1000)
    score -= len(candidate.warnings) * 50
    score -= min(len(candidate.cleaned_text), 100)
    return replace(candidate, score=score)


def select_best_ocr_candidate(
    target_id: str,
    candidates: tuple[OcrCandidateResult, ...] | list[OcrCandidateResult],
) -> OcrCandidateResult | None:
    if not candidates:
        return None
    return sorted(
        (score_ocr_candidate(candidate) for candidate in candidates),
        key=lambda item: item.score,
        reverse=True,
    )[0]


def parse_calibration_price(raw_text: str) -> ParsedCalibrationPrice:
    cleaned = clean_ocr_text(raw_text)
    if cleaned in _PLACEHOLDERS:
        raise PriceParseError("Price text is a placeholder.")
    compact_match = _COMPACT_SUFFIX_PRICE_RE.fullmatch(cleaned)
    if compact_match is not None:
        number = compact_match.group("number")
        unit = compact_match.group("unit").upper()
        b_value = int(number.replace(",", "")) if unit == "B" and "." not in number else None
        return ParsedCalibrationPrice(
            raw_text=raw_text,
            cleaned_text=cleaned,
            price_type=f"{unit.lower()}_suffix",
            b_value=b_value,
            base_value=PriceParser().parse(cleaned),
            unit=unit,
        )
    if _FULL_NUMERIC_PRICE_RE.fullmatch(cleaned) is not None:
        return ParsedCalibrationPrice(
            raw_text=raw_text,
            cleaned_text=cleaned,
            price_type="full_numeric",
            b_value=None,
            base_value=int(cleaned.replace(",", "")),
            unit=None,
        )
    raise PriceParseError("Price text does not match a supported calibration format.")


def parse_quantity(raw_text: str) -> int:
    cleaned = clean_ocr_text(raw_text)
    if cleaned in _PLACEHOLDERS:
        raise PriceParseError("Quantity text is a placeholder.")
    if _QUANTITY_RE.fullmatch(cleaned) is None:
        raise PriceParseError("Quantity text must be a positive integer.")
    return int(cleaned)


def parse_direct_order_row(target_id: str, raw_text: str) -> DirectOrderRowParseResult:
    cleaned = clean_ocr_text(raw_text)
    if target_id not in DIRECT_ORDER_ROW_TARGETS:
        raise SuppliedImageOcrError(f"Unsupported direct order-row target {target_id!r}.")
    if cleaned in _PLACEHOLDERS:
        return DirectOrderRowParseResult(
            target_id=target_id,
            raw_text=raw_text,
            cleaned_text=cleaned,
            valid=False,
            status="placeholder",
            message="Direct order-row OCR text is a placeholder.",
        )
    pattern = _BUY_ORDER_ROW_RE if target_id == "buy.order_table_last_row" else _SELL_ORDER_ROW_RE
    match = pattern.fullmatch(cleaned)
    if match is None:
        expected = "price then quantity" if target_id.startswith("buy.") else "quantity then price"
        return DirectOrderRowParseResult(
            target_id=target_id,
            raw_text=raw_text,
            cleaned_text=cleaned,
            valid=False,
            status="invalid",
            message=f"Direct order-row OCR text must contain {expected}.",
        )
    price_raw = match.group("price")
    quantity_raw = match.group("quantity")
    price = parse_calibration_price(price_raw)
    quantity = parse_quantity(quantity_raw)
    return DirectOrderRowParseResult(
        target_id=target_id,
        raw_text=raw_text,
        cleaned_text=cleaned,
        valid=True,
        status="parsed",
        message="Direct order-row price and quantity parsed successfully.",
        order_price_raw=price_raw,
        order_price_b_value=price.b_value,
        order_price_base_value=price.base_value,
        order_quantity_raw=quantity_raw,
        order_quantity_value=quantity,
    )


def prices_equivalent(price_a: str, price_b: str) -> bool:
    try:
        return parse_calibration_price(price_a).base_value == parse_calibration_price(price_b).base_value
    except PriceParseError:
        return False


def _parse_target_values(
    target_id: str,
    raw_text: str,
) -> tuple[str, str, dict[str, Any], int | None, str]:
    if target_id in PRICE_TARGETS:
        try:
            price = parse_calibration_price(raw_text)
        except PriceParseError as exc:
            return ("parse_failed", "price", {}, None, f"OCR price parse failed: {exc}")
        values = {
            "price_raw": price.cleaned_text,
            "price_b_value": price.b_value,
            "price_unit": price.unit,
            "price_base_value": price.base_value,
        }
        return ("parsed", f"price_{price.price_type}", values, price.base_value, "OCR price parsed.")
    if target_id.endswith(".price"):
        try:
            price = parse_calibration_price(raw_text)
        except PriceParseError as exc:
            return ("parse_failed", "price", {}, None, f"OCR split price parse failed: {exc}")
        values = {
            "price_raw": price.cleaned_text,
            "price_b_value": price.b_value,
            "price_unit": price.unit,
            "price_base_value": price.base_value,
        }
        return ("parsed", f"price_{price.price_type}", values, price.base_value, "OCR split price parsed.")
    if target_id.endswith(".quantity"):
        try:
            quantity = parse_quantity(raw_text)
        except PriceParseError as exc:
            return ("parse_failed", "quantity", {}, None, f"OCR split quantity parse failed: {exc}")
        return (
            "parsed",
            "quantity",
            {"order_quantity_raw": clean_ocr_text(raw_text), "order_quantity_value": quantity},
            None,
            "OCR split quantity parsed.",
        )
    if target_id in DIRECT_ORDER_ROW_TARGETS:
        row = parse_direct_order_row(target_id, raw_text)
        values = {
            "order_price_raw": row.order_price_raw,
            "order_price_b_value": row.order_price_b_value,
            "order_price_base_value": row.order_price_base_value,
            "order_quantity_raw": row.order_quantity_raw,
            "order_quantity_value": row.order_quantity_value,
            "order_row_valid": row.valid,
        }
        parsed_type = "buy_direct_order_row" if target_id.startswith("buy.") else "sell_direct_order_row"
        return (row.status, parsed_type, values, row.order_price_base_value, row.message)
    return ("not_applicable", "raw_text", {}, None, "No structured parser is configured for this target.")


def _calibration_result_from_read(result: FixedCoordinateOcrReadResult) -> FixedOcrCalibrationTargetResult:
    resolved = result.resolved_region
    metadata = result.metadata
    preprocessing = metadata.get("preprocessing", {})
    warning_values = [metadata.get("warning")]
    warning_values.extend(resolved.get("warnings", []))
    warning_values.extend(metadata.get("warnings", []))
    candidate_values = metadata.get("ocr_candidates", [])
    candidates = tuple(
        _candidate_from_dict(candidate)
        for candidate in candidate_values
        if isinstance(candidate, dict)
    )
    selected_candidate = metadata.get("selected_candidate")
    selected_cleaned_text = (
        str(selected_candidate.get("cleaned_text"))
        if isinstance(selected_candidate, dict) and selected_candidate.get("cleaned_text") is not None
        else clean_ocr_text(result.raw_text)
    )
    return FixedOcrCalibrationTargetResult(
        target_id=result.target_id,
        local_region=deepcopy(resolved.get("live_client_region", {})),
        screen_or_capture_region=deepcopy(resolved.get("screen_region", {})),
        coordinate_mode=str(resolved.get("metadata", {}).get("coordinate_mode", "physical")),
        preprocess_mode=str(preprocessing.get("mode", "none")),
        raw_text=result.raw_text,
        cleaned_text=selected_cleaned_text,
        parsed_status=str(metadata.get("parsed_status", "not_applicable")),
        parsed_type=str(metadata.get("parsed_type", "raw_text")),
        parsed_values=deepcopy(metadata.get("parsed_values", {})),
        warnings=tuple(str(value) for value in warning_values if value),
        crop_path=result.crop_saved_path,
        confidence=result.confidence,
        tesseract_config_id=metadata.get("tesseract_config_id"),
        parse_source=str(metadata.get("parse_source", "direct" if metadata.get("parsed_status") == "parsed" else "not_parsed")),
        candidates=candidates,
    )


def build_ocr_calibration_summary(
    workflow: str,
    results: tuple[FixedOcrCalibrationTargetResult, ...],
) -> dict[str, Any]:
    clean_workflow = workflow_filter(workflow)
    by_target = {result.target_id: result for result in results}
    summary: dict[str, Any] = {"workflow": clean_workflow, "diagnostic_only": True}
    if clean_workflow in {"buy", "all"}:
        summary["buy"] = _build_buy_summary(by_target)
    if clean_workflow in {"sell", "all"}:
        summary["sell"] = _build_sell_summary(by_target)
    return summary


def _build_buy_summary(results: dict[str, FixedOcrCalibrationTargetResult]) -> dict[str, Any]:
    max_price = results.get("buy.max_price")
    price_input = results.get("buy.price_input")
    row = results.get("buy.order_table_last_row")
    max_base = _parsed_value(max_price, "price_base_value")
    input_base = _parsed_value(price_input, "price_base_value")
    row_base = _parsed_value(row, "order_price_base_value")
    quantity = _parsed_value(row, "order_quantity_value")
    return {
        "max_price_raw": max_price.raw_text if max_price else None,
        "max_price_parsed": max_base,
        "price_input_raw": price_input.raw_text if price_input else None,
        "price_input_parsed": input_base,
        "price_input_matches_max_price": _optional_equal(input_base, max_base),
        "order_last_row_raw": row.raw_text if row else None,
        "order_last_row_price_raw": _parsed_value(row, "order_price_raw"),
        "order_last_row_price_parsed": row_base,
        "order_last_row_quantity_raw": _parsed_value(row, "order_quantity_raw"),
        "order_last_row_quantity_parsed": quantity,
        "order_last_row_valid": bool(_parsed_value(row, "order_row_valid")),
        "order_last_row_source": row.parse_source if row else None,
        "buy_success_condition_preview": {
            "price_equals_current_max_price": _optional_equal(row_base, max_base),
            "quantity_less_than_5": quantity < 5 if isinstance(quantity, int) else None,
        },
    }


def _build_sell_summary(results: dict[str, FixedOcrCalibrationTargetResult]) -> dict[str, Any]:
    min_price = results.get("sell.min_price")
    price_input = results.get("sell.price_input")
    row = results.get("sell.order_table_first_row")
    min_base = _parsed_value(min_price, "price_base_value")
    input_base = _parsed_value(price_input, "price_base_value")
    row_base = _parsed_value(row, "order_price_base_value")
    quantity = _parsed_value(row, "order_quantity_value")
    return {
        "min_price_raw": min_price.raw_text if min_price else None,
        "min_price_parsed": min_base,
        "price_input_raw": price_input.raw_text if price_input else None,
        "price_input_parsed": input_base,
        "price_input_matches_min_price": _optional_equal(input_base, min_base),
        "order_first_row_raw": row.raw_text if row else None,
        "order_first_row_quantity_raw": _parsed_value(row, "order_quantity_raw"),
        "order_first_row_quantity_parsed": quantity,
        "order_first_row_price_raw": _parsed_value(row, "order_price_raw"),
        "order_first_row_price_parsed": row_base,
        "order_first_row_valid": bool(_parsed_value(row, "order_row_valid")),
        "order_first_row_source": row.parse_source if row else None,
        "sell_success_condition_preview": {
            "price_equals_current_min_price": _optional_equal(row_base, min_base),
            "quantity_less_than_3": quantity < 3 if isinstance(quantity, int) else None,
        },
    }


def _parsed_value(result: FixedOcrCalibrationTargetResult | None, key: str) -> Any:
    return result.parsed_values.get(key) if result is not None else None


def _optional_equal(value_a: Any, value_b: Any) -> bool | None:
    if value_a is None or value_b is None:
        return None
    return value_a == value_b


def _candidate_from_dict(data: dict[str, Any]) -> OcrCandidateResult:
    return OcrCandidateResult(
        target_id=str(data.get("target_id", "")),
        preprocess_mode=str(data.get("preprocess_mode", "none")),
        tesseract_config_id=str(data.get("tesseract_config_id", DEFAULT_TESSERACT_CONFIG_ID)),
        raw_text=str(data.get("raw_text", "")),
        cleaned_text=str(data.get("cleaned_text", "")),
        confidence=data.get("confidence"),
        parse_status=str(data.get("parse_status", "parse_failed")),
        parsed_type=str(data.get("parsed_type", "unknown")),
        parsed_values=deepcopy(data.get("parsed_values", {})),
        warnings=tuple(data.get("warnings", ())),
        score=int(data.get("score", 0)),
        parse_source=str(data.get("parse_source", "not_parsed")),
        crop_path=data.get("crop_path"),
        metadata=deepcopy(data.get("metadata", {})),
    )


def _unavailable_candidate(
    target_id: str,
    preprocessing: dict[str, Any],
    config: OcrCandidateConfig,
    message: str,
) -> OcrCandidateResult:
    return OcrCandidateResult(
        target_id=target_id,
        preprocess_mode=str(preprocessing.get("mode", "none")),
        tesseract_config_id=config.config_id,
        raw_text="",
        cleaned_text="",
        confidence=None,
        parse_status="parse_failed",
        parsed_type=config.expected_type,
        warnings=(message,),
        score=0,
        metadata={"tesseract_config": config.to_dict(), "ocr_unavailable": True},
    )


def _price_from_candidate(candidate: OcrCandidateResult) -> int | None:
    values = candidate.parsed_values
    for key in ("price_base_value", "order_price_base_value"):
        value = values.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _average_confidence(value_a: float | None, value_b: float | None) -> float | None:
    values = [value for value in (value_a, value_b) if value is not None]
    if not values:
        return None
    return sum(values) / len(values)


def _json_dumps(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, sort_keys=True)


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


def _success_message(target_id: str) -> str:
    if target_id in {"buy.order_table_last_row", "sell.order_table_first_row"}:
        return "Fixed-coordinate OCR read and direct order-row parsing completed; result is diagnostic-only."
    return "Fixed-coordinate OCR read completed."


def _target_warning(target_id: str) -> str | None:
    if target_id in {"buy.price_input", "sell.price_input"}:
        return (
            "Price input appears potentially selected/highlighted; OCR may be less stable. "
            "User should move focus manually before OCR if needed."
        )
    return None


def _required_text(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SuppliedImageOcrError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _normalize_requested_preprocessing(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SuppliedImageOcrError("OCR preprocessing mode is required.")
    clean = value.strip().lower()
    if clean == "from-profile":
        return clean
    return normalize_preprocessing_mode(clean)
