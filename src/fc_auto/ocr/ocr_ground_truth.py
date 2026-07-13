from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from fc_auto.domain.errors import SuppliedImageOcrError
from fc_auto.ocr.ocr_calibration_report import (
    OcrCalibrationTargetReport,
    OcrMultiTargetCalibrationReport,
)


GROUND_TRUTH_STATUSES = (
    "match",
    "parsed_price_match",
    "raw_text_mismatch",
    "parsed_price_mismatch",
    "missing_expected",
    "missing_actual",
    "parse_failed",
    "review_needed",
)


@dataclass(frozen=True, slots=True)
class OcrGroundTruthExpectation:
    target_id: str
    raw_text: str | None = None
    parsed_price: int | None = None
    raw_text_contains: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _required(self.target_id, "target_id"))
        if self.raw_text is not None and not isinstance(self.raw_text, str):
            raise SuppliedImageOcrError("Ground-truth raw_text must be a string when provided.")
        if self.parsed_price is not None and not _is_non_negative_int(self.parsed_price):
            raise SuppliedImageOcrError("Ground-truth parsed_price must be a non-negative integer when provided.")
        fragments = tuple(str(fragment) for fragment in self.raw_text_contains)
        if any(not fragment.strip() for fragment in fragments):
            raise SuppliedImageOcrError("Ground-truth raw_text_contains fragments must be non-empty strings.")
        object.__setattr__(self, "raw_text_contains", fragments)
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def has_checks(self) -> bool:
        return self.raw_text is not None or self.parsed_price is not None or bool(self.raw_text_contains)

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "raw_text": self.raw_text,
            "parsed_price": self.parsed_price,
            "raw_text_contains": list(self.raw_text_contains),
            "metadata": deepcopy(self.metadata),
        }

    @classmethod
    def from_dict(cls, target_id: str, data: dict[str, Any]) -> "OcrGroundTruthExpectation":
        if not isinstance(data, dict):
            raise SuppliedImageOcrError(f"Ground-truth expectation for {target_id!r} must be an object.")
        raw_contains = data.get("raw_text_contains", ())
        if raw_contains is None:
            raw_contains = ()
        if isinstance(raw_contains, str):
            raw_contains = (raw_contains,)
        if not isinstance(raw_contains, (list, tuple)):
            raise SuppliedImageOcrError("raw_text_contains must be a string or list of strings.")
        return cls(
            target_id=target_id,
            raw_text=data.get("raw_text"),
            parsed_price=data.get("parsed_price"),
            raw_text_contains=tuple(str(item) for item in raw_contains),
            metadata=deepcopy(data.get("metadata", {})),
        )


@dataclass(frozen=True, slots=True)
class OcrGroundTruthComparisonResult:
    target_id: str
    status: str
    success: bool
    message: str
    expectation: OcrGroundTruthExpectation | None = None
    actual: OcrCalibrationTargetReport | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _required(self.target_id, "target_id"))
        object.__setattr__(self, "status", _status(self.status))
        if not isinstance(self.success, bool):
            raise SuppliedImageOcrError("Ground-truth comparison success must be a boolean.")
        object.__setattr__(self, "message", _required(self.message, "message"))
        if self.expectation is not None and not isinstance(self.expectation, OcrGroundTruthExpectation):
            raise SuppliedImageOcrError("Ground-truth comparison expectation is invalid.")
        if self.actual is not None and not isinstance(self.actual, OcrCalibrationTargetReport):
            raise SuppliedImageOcrError("Ground-truth comparison actual report is invalid.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "status": self.status,
            "success": self.success,
            "message": self.message,
            "expectation": self.expectation.to_dict() if self.expectation is not None else None,
            "actual": self.actual.to_dict() if self.actual is not None else None,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class OcrGroundTruthCalibrationReport:
    image_path: str
    workflow: str
    success: bool
    results: tuple[OcrGroundTruthComparisonResult, ...]
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "image_path", _required(self.image_path, "image_path"))
        object.__setattr__(self, "workflow", _required(self.workflow, "workflow"))
        if not isinstance(self.success, bool):
            raise SuppliedImageOcrError("Ground-truth calibration report success must be a boolean.")
        object.__setattr__(self, "results", tuple(self.results))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "image_path": self.image_path,
            "workflow": self.workflow,
            "success": self.success,
            "results": [result.to_dict() for result in self.results],
            "created_at": self.created_at.isoformat(),
            "metadata": deepcopy(self.metadata),
        }


class OcrGroundTruthComparisonService:
    def __init__(self, expectations: dict[str, OcrGroundTruthExpectation]) -> None:
        self._expectations = _normalize_expectations(expectations)

    @property
    def expectations(self) -> dict[str, OcrGroundTruthExpectation]:
        return dict(self._expectations)

    def compare_report(self, report: OcrMultiTargetCalibrationReport) -> OcrGroundTruthCalibrationReport:
        if not isinstance(report, OcrMultiTargetCalibrationReport):
            raise SuppliedImageOcrError("Ground-truth comparison requires an OCR calibration report.")
        actual_by_target = {target.target_id: target for target in report.target_reports}
        ordered_target_ids = tuple(dict.fromkeys(tuple(actual_by_target) + tuple(self._expectations)))
        results = tuple(
            self.compare_target(
                target_id,
                actual=actual_by_target.get(target_id),
                expectation=self._expectations.get(target_id),
            )
            for target_id in ordered_target_ids
        )
        return OcrGroundTruthCalibrationReport(
            image_path=report.image_path,
            workflow=report.workflow,
            success=all(result.success for result in results),
            results=results,
            metadata={
                "expected_count": len(self._expectations),
                "actual_count": len(actual_by_target),
                "statuses": _status_counts(results),
                "supplied_image_only": True,
            },
        )

    def compare_target(
        self,
        target_id: str,
        *,
        actual: OcrCalibrationTargetReport | None,
        expectation: OcrGroundTruthExpectation | None,
    ) -> OcrGroundTruthComparisonResult:
        clean_target = _required(target_id, "target_id")
        if expectation is None:
            return OcrGroundTruthComparisonResult(
                target_id=clean_target,
                status="missing_expected",
                success=False,
                message="No ground-truth expectation was provided for this OCR target.",
                actual=actual,
            )
        if not expectation.has_checks:
            return OcrGroundTruthComparisonResult(
                target_id=clean_target,
                status="review_needed",
                success=False,
                message="Ground-truth expectation does not define raw text, parsed price, or text fragments.",
                expectation=expectation,
                actual=actual,
            )
        if actual is None:
            return OcrGroundTruthComparisonResult(
                target_id=clean_target,
                status="missing_actual",
                success=False,
                message="OCR calibration report did not contain an actual result for this target.",
                expectation=expectation,
            )

        best = actual.best_candidate.result
        if actual.value_type in {"price", "price_input"}:
            return _compare_price_target(clean_target, expectation=expectation, actual=actual)
        if not best.raw_text.strip():
            return OcrGroundTruthComparisonResult(
                target_id=clean_target,
                status="missing_actual",
                success=False,
                message="OCR returned no actual raw text for this target.",
                expectation=expectation,
                actual=actual,
            )
        return _compare_raw_target(clean_target, expectation=expectation, actual=actual)


def load_ground_truth_file(path: Path | str) -> dict[str, OcrGroundTruthExpectation]:
    ground_truth_path = Path(path)
    if not ground_truth_path.exists():
        raise SuppliedImageOcrError(f"Ground-truth file does not exist: {ground_truth_path}.")
    if not ground_truth_path.is_file():
        raise SuppliedImageOcrError(f"Ground-truth path is not a file: {ground_truth_path}.")
    try:
        data = json.loads(ground_truth_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SuppliedImageOcrError(f"Ground-truth JSON is invalid: {exc}") from exc
    return expectations_from_dict(data)


def expectations_from_dict(data: dict[str, Any]) -> dict[str, OcrGroundTruthExpectation]:
    if not isinstance(data, dict):
        raise SuppliedImageOcrError("Ground-truth data must be a JSON object.")
    raw_expectations = data.get("expectations", data)
    if not isinstance(raw_expectations, dict):
        raise SuppliedImageOcrError("Ground-truth expectations must be an object.")
    return {
        _required(target_id, "target_id"): OcrGroundTruthExpectation.from_dict(target_id, expectation)
        for target_id, expectation in raw_expectations.items()
    }


def expectation_from_assignment(assignment: str) -> OcrGroundTruthExpectation:
    if not isinstance(assignment, str) or "=" not in assignment:
        raise SuppliedImageOcrError("Expected target assignment must use target=value format.")
    target_id, value = assignment.split("=", 1)
    target_id = _required(target_id, "target_id")
    raw_value = value.strip()
    if not raw_value:
        raise SuppliedImageOcrError("Expected target assignment value must be non-empty.")
    try:
        parsed_price = int(raw_value)
    except ValueError:
        parsed_price = None
    return OcrGroundTruthExpectation(
        target_id=target_id,
        raw_text=None if parsed_price is not None else raw_value,
        parsed_price=parsed_price,
    )


def merge_expectations(
    *expectation_sets: dict[str, OcrGroundTruthExpectation],
) -> dict[str, OcrGroundTruthExpectation]:
    merged: dict[str, OcrGroundTruthExpectation] = {}
    for expectation_set in expectation_sets:
        for target_id, expectation in expectation_set.items():
            merged[_required(target_id, "target_id")] = expectation
    return merged


def _compare_price_target(
    target_id: str,
    *,
    expectation: OcrGroundTruthExpectation,
    actual: OcrCalibrationTargetReport,
) -> OcrGroundTruthComparisonResult:
    best = actual.best_candidate.result
    if best.parsed_price is None:
        return OcrGroundTruthComparisonResult(
            target_id=target_id,
            status="parse_failed",
            success=False,
            message="Actual OCR text could not be parsed as a price.",
            expectation=expectation,
            actual=actual,
        )
    if expectation.parsed_price is not None and best.parsed_price != expectation.parsed_price:
        return OcrGroundTruthComparisonResult(
            target_id=target_id,
            status="parsed_price_mismatch",
            success=False,
            message=f"Parsed price mismatch: expected {expectation.parsed_price}, got {best.parsed_price}.",
            expectation=expectation,
            actual=actual,
        )
    raw_result = _raw_text_status(expectation, best.raw_text)
    if raw_result is not None:
        return OcrGroundTruthComparisonResult(
            target_id=target_id,
            status=raw_result[0],
            success=raw_result[0] in {"match", "parsed_price_match"},
            message=raw_result[1],
            expectation=expectation,
            actual=actual,
        )
    return OcrGroundTruthComparisonResult(
        target_id=target_id,
        status="parsed_price_match",
        success=True,
        message="Parsed price matches expected ground truth.",
        expectation=expectation,
        actual=actual,
    )


def _compare_raw_target(
    target_id: str,
    *,
    expectation: OcrGroundTruthExpectation,
    actual: OcrCalibrationTargetReport,
) -> OcrGroundTruthComparisonResult:
    best = actual.best_candidate.result
    raw_result = _raw_text_status(expectation, best.raw_text)
    if raw_result is None:
        return OcrGroundTruthComparisonResult(
            target_id=target_id,
            status="review_needed",
            success=False,
            message="No raw-text ground truth was provided for this non-price target.",
            expectation=expectation,
            actual=actual,
        )
    return OcrGroundTruthComparisonResult(
        target_id=target_id,
        status=raw_result[0],
        success=raw_result[0] == "match",
        message=raw_result[1],
        expectation=expectation,
        actual=actual,
    )


def _raw_text_status(expectation: OcrGroundTruthExpectation, raw_text: str) -> tuple[str, str] | None:
    actual = _normalize_text(raw_text)
    if expectation.raw_text is not None and actual != _normalize_text(expectation.raw_text):
        return "raw_text_mismatch", f"Raw text mismatch: expected {expectation.raw_text!r}, got {raw_text!r}."
    for fragment in expectation.raw_text_contains:
        if _normalize_text(fragment) not in actual:
            return "raw_text_mismatch", f"Raw text is missing expected fragment {fragment!r}."
    if expectation.raw_text is not None or expectation.raw_text_contains:
        return "match", "Raw text matches expected ground truth."
    return None


def _normalize_expectations(
    expectations: dict[str, OcrGroundTruthExpectation],
) -> dict[str, OcrGroundTruthExpectation]:
    normalized: dict[str, OcrGroundTruthExpectation] = {}
    for target_id, expectation in expectations.items():
        clean_target = _required(target_id, "target_id")
        if not isinstance(expectation, OcrGroundTruthExpectation):
            raise SuppliedImageOcrError("Ground-truth expectation values must be expectation objects.")
        if expectation.target_id != clean_target:
            raise SuppliedImageOcrError("Ground-truth expectation key does not match its target_id.")
        normalized[clean_target] = expectation
    return normalized


def _status_counts(results: tuple[OcrGroundTruthComparisonResult, ...]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for result in results:
        counts[result.status] = counts.get(result.status, 0) + 1
    return counts


def _normalize_text(text: str) -> str:
    return " ".join(text.strip().split())


def _status(value: object) -> str:
    clean = _required(value, "status")
    if clean not in GROUND_TRUTH_STATUSES:
        raise SuppliedImageOcrError(f"Unsupported ground-truth comparison status {clean!r}.")
    return clean


def _required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SuppliedImageOcrError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _is_non_negative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0
