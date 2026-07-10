from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fc_auto.domain.errors import OcrReadContractError, SuppliedImageOcrError
from fc_auto.ocr.ocr_preprocessing import expand_preprocessing_modes
from fc_auto.ocr.read_contracts import OcrReadContract, OcrReadContractRegistry
from fc_auto.ocr.supplied_image_ocr import SuppliedImageOcrPipeline, SuppliedImageOcrReadResult


BUY_OCR_TARGETS = ("buy.max_price", "buy.price_input", "buy.order_table_last_row")
SELL_OCR_TARGETS = ("sell.min_price", "sell.price_input", "sell.order_table_first_row")
ALL_OCR_TARGETS = BUY_OCR_TARGETS + SELL_OCR_TARGETS


@dataclass(frozen=True, slots=True)
class OcrCalibrationCandidate:
    result: SuppliedImageOcrReadResult
    score: int
    rank: int
    best: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.result, SuppliedImageOcrReadResult):
            raise SuppliedImageOcrError("OCR calibration candidate requires a supplied-image OCR result.")
        if not _is_non_negative_int(self.score):
            raise SuppliedImageOcrError("OCR calibration candidate score must be a non-negative integer.")
        if not _is_positive_int(self.rank):
            raise SuppliedImageOcrError("OCR calibration candidate rank must be a positive integer.")
        if not isinstance(self.best, bool):
            raise SuppliedImageOcrError("OCR calibration candidate best flag must be a boolean.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def target_id(self) -> str:
        return self.result.target_id

    @property
    def region_id(self) -> str:
        return self.result.region_id

    @property
    def preprocessing_mode(self) -> str:
        preprocessing = self.result.metadata.get("preprocessing", {})
        if isinstance(preprocessing, dict):
            mode = preprocessing.get("mode")
            if isinstance(mode, str) and mode.strip():
                return mode.strip()
        return "unknown"

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "region_id": self.region_id,
            "preprocessing_mode": self.preprocessing_mode,
            "raw_text": self.result.raw_text,
            "normalized_text": self.result.normalized_text,
            "parsed_price": self.result.parsed_price,
            "confidence": self.result.confidence,
            "success": self.result.success,
            "parse_success": self.result.metadata.get("parse_success"),
            "score": self.score,
            "rank": self.rank,
            "best": self.best,
            "message": self.result.message,
            "read_result": self.result.to_dict(),
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class OcrCalibrationTargetReport:
    target_id: str
    workflow_type: str
    region_id: str
    value_type: str
    candidates: tuple[OcrCalibrationCandidate, ...]
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _required(self.target_id, "target_id"))
        object.__setattr__(self, "workflow_type", _workflow_type(self.workflow_type))
        object.__setattr__(self, "region_id", _required(self.region_id, "region_id"))
        object.__setattr__(self, "value_type", _required(self.value_type, "value_type"))
        object.__setattr__(self, "candidates", tuple(self.candidates))
        if not self.candidates:
            raise SuppliedImageOcrError("OCR calibration target report requires at least one candidate.")
        best_count = sum(1 for candidate in self.candidates if candidate.best)
        if best_count != 1:
            raise SuppliedImageOcrError("OCR calibration target report requires exactly one best candidate.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def best_candidate(self) -> OcrCalibrationCandidate:
        return next(candidate for candidate in self.candidates if candidate.best)

    @property
    def success(self) -> bool:
        if self.value_type in {"price", "price_input"}:
            return self.best_candidate.result.success and self.best_candidate.result.parsed_price is not None
        return self.best_candidate.result.success

    def to_dict(self) -> dict[str, Any]:
        best = self.best_candidate
        return {
            "target_id": self.target_id,
            "workflow_type": self.workflow_type,
            "region_id": self.region_id,
            "value_type": self.value_type,
            "success": self.success,
            "best_mode": best.preprocessing_mode,
            "best_score": best.score,
            "best_result": best.to_dict(),
            "candidates": [candidate.to_dict() for candidate in self.candidates],
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class OcrMultiTargetCalibrationReport:
    image_path: str
    workflow: str
    backend: str
    success: bool
    target_reports: tuple[OcrCalibrationTargetReport, ...]
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "image_path", _required(self.image_path, "image_path"))
        object.__setattr__(self, "workflow", _workflow_filter(self.workflow))
        object.__setattr__(self, "backend", _required(self.backend, "backend"))
        if not isinstance(self.success, bool):
            raise SuppliedImageOcrError("OCR calibration report success must be a boolean.")
        object.__setattr__(self, "target_reports", tuple(self.target_reports))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "image_path": self.image_path,
            "workflow": self.workflow,
            "backend": self.backend,
            "success": self.success,
            "target_reports": [report.to_dict() for report in self.target_reports],
            "created_at": self.created_at.isoformat(),
            "metadata": deepcopy(self.metadata),
        }


class OcrCalibrationReportService:
    def __init__(
        self,
        *,
        pipeline: SuppliedImageOcrPipeline,
        registry: OcrReadContractRegistry | None = None,
    ) -> None:
        if not isinstance(pipeline, SuppliedImageOcrPipeline):
            raise SuppliedImageOcrError("OCR calibration report service requires a supplied-image OCR pipeline.")
        self._pipeline = pipeline
        self._registry = registry or OcrReadContractRegistry()

    def build_report(
        self,
        image_path: Path | str,
        *,
        workflow: str = "all",
        target_ids: tuple[str, ...] | list[str] | None = None,
        preprocessing_modes: tuple[str, ...] | list[str] | None = None,
        compare_preprocessing: bool = False,
        backend: str = "none",
        metadata: dict[str, Any] | None = None,
    ) -> OcrMultiTargetCalibrationReport:
        clean_workflow = _workflow_filter(workflow)
        targets = tuple(target_ids) if target_ids is not None else targets_for_workflow(clean_workflow)
        modes = _expand_modes(preprocessing_modes, compare_preprocessing=compare_preprocessing)
        target_reports = tuple(
            self._build_target_report(image_path, target, modes=modes)
            for target in targets
        )
        return OcrMultiTargetCalibrationReport(
            image_path=str(image_path),
            workflow=clean_workflow,
            backend=backend,
            success=all(report.success for report in target_reports),
            target_reports=target_reports,
            metadata={
                "target_count": len(target_reports),
                "targets": targets,
                "preprocessing_modes": modes,
                "compare_preprocessing": len(modes) > 1,
                "supplied_image_only": True,
                **deepcopy(metadata or {}),
            },
        )

    def _build_target_report(
        self,
        image_path: Path | str,
        target_id: str,
        *,
        modes: tuple[str, ...],
    ) -> OcrCalibrationTargetReport:
        contract = self._get_contract(target_id)
        if len(modes) > 1:
            read_report = self._pipeline.compare_preprocessing(image_path, contract.key, preprocessing_modes=modes)
            results = read_report.results
        else:
            results = (self._pipeline.read_target(image_path, contract.key, preprocessing_mode=modes[0]),)

        scored = [(index, result, _score_result(result, contract)) for index, result in enumerate(results)]
        best_index = max(scored, key=lambda item: (item[2], -item[0]))[0]
        ranked_indexes = {
            id(result): rank
            for rank, (_index, result, _score) in enumerate(
                sorted(scored, key=lambda item: (-item[2], item[0])),
                start=1,
            )
        }
        candidates = tuple(
            OcrCalibrationCandidate(
                result=result,
                score=score,
                rank=ranked_indexes[id(result)],
                best=index == best_index,
                metadata={"mode_order": index},
            )
            for index, result, score in scored
        )
        return OcrCalibrationTargetReport(
            target_id=contract.key,
            workflow_type=contract.workflow_type,
            region_id=contract.region_id,
            value_type=contract.value_type,
            candidates=candidates,
            metadata={"contract": contract.to_dict()},
        )

    def _get_contract(self, target_id: str) -> OcrReadContract:
        try:
            return self._registry.get(target_id)
        except OcrReadContractError as exc:
            raise SuppliedImageOcrError(str(exc)) from exc


def targets_for_workflow(workflow: str) -> tuple[str, ...]:
    clean_workflow = _workflow_filter(workflow)
    if clean_workflow == "buy":
        return BUY_OCR_TARGETS
    if clean_workflow == "sell":
        return SELL_OCR_TARGETS
    return ALL_OCR_TARGETS


def _score_result(result: SuppliedImageOcrReadResult, contract: OcrReadContract) -> int:
    score = 0
    if result.success:
        score += 1_000
    parse_success = result.metadata.get("parse_success")
    if contract.value_type in {"price", "price_input"} and parse_success is True and result.parsed_price is not None:
        score += 500
    if contract.value_type == "order_row" and result.raw_text.strip():
        score += 200
    if result.confidence is not None:
        score += int(result.confidence * 100)
    return score


def _expand_modes(
    preprocessing_modes: tuple[str, ...] | list[str] | None,
    *,
    compare_preprocessing: bool,
) -> tuple[str, ...]:
    if preprocessing_modes is None:
        return expand_preprocessing_modes("none", compare=compare_preprocessing)
    expanded: list[str] = []
    for mode in preprocessing_modes:
        expanded.extend(expand_preprocessing_modes(mode, compare=False))
    return tuple(dict.fromkeys(expanded))


def _workflow_filter(value: object) -> str:
    clean = _required(value, "workflow").lower()
    if clean not in {"buy", "sell", "all"}:
        raise SuppliedImageOcrError(f"Unsupported OCR calibration workflow {clean!r}.")
    return clean


def _workflow_type(value: object) -> str:
    clean = _required(value, "workflow_type").upper()
    if clean not in {"BUY", "SELL"}:
        raise SuppliedImageOcrError(f"Unsupported OCR calibration workflow type {clean!r}.")
    return clean


def _required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SuppliedImageOcrError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _is_non_negative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1
