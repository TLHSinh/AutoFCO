from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from math import ceil
from pathlib import Path
from typing import Any

from fc_auto.vision.ui_detection_alignment import RegionAlignmentDimensions
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.region_guard import RegionGuard, SafeRegion
from fc_auto.vision.ui_detection_alignment import (
    UiDetectionAlignmentChecker,
    UiDetectionAlignmentReport,
    UiDetectionAlignmentResult,
)
from fc_auto.vision.ui_detection_budget import (
    UiDetectionBudgetChecker,
    UiDetectionBudgetReport,
    UiDetectionBudgetResult,
)
from fc_auto.vision.ui_detector_scope import FUTURE_POPUP_TARGETS, UiDetectionTarget


AUTOMATION_READY_ROI = "automation_ready_roi"
EXPANDED_ROI_READY = "expanded_roi_ready"
DIAGNOSTIC_ONLY_ROI = "diagnostic_only_roi"
FALLBACK_ROI_REQUIRED = "fallback_roi_required"
NEEDS_MANUAL_REVIEW = "needs_manual_review"
NOT_READY = "not_ready"
DEFAULT_EXPANSION_PIXEL_PADDING = 20
DEFAULT_EXPANSION_RATIO = 0.15
DEFAULT_EXPANSION_MAX_PADDING = 80


@dataclass(frozen=True, slots=True)
class ExpandedRoi:
    original_region_id: str
    parent_region_id: str | None
    pixel_padding: int
    ratio_padding_x: int
    ratio_padding_y: int
    effective_padding_x: int
    effective_padding_y: int
    x: int
    y: int
    width: int
    height: int
    template_fits: bool
    parent_clamped: bool
    fallback_parent_required: bool
    estimated_cost: int | None
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_region_id": self.original_region_id,
            "parent_region_id": self.parent_region_id,
            "pixel_padding": self.pixel_padding,
            "ratio_padding_x": self.ratio_padding_x,
            "ratio_padding_y": self.ratio_padding_y,
            "effective_padding_x": self.effective_padding_x,
            "effective_padding_y": self.effective_padding_y,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "template_fits": self.template_fits,
            "parent_clamped": self.parent_clamped,
            "fallback_parent_required": self.fallback_parent_required,
            "estimated_cost": self.estimated_cost,
            "message": self.message,
        }


@dataclass(frozen=True, slots=True)
class UiDetectionRoiResult:
    target_id: str
    template_filename: str
    primary_region_id: str
    selected_region_id: str | None
    fallback_region_id: str | None
    budget_status: str
    alignment_status: str
    roi_status: str
    recommendation: str
    automation_ready: bool
    message: str
    expanded_roi: ExpandedRoi | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "template_filename": self.template_filename,
            "primary_region_id": self.primary_region_id,
            "selected_region_id": self.selected_region_id,
            "fallback_region_id": self.fallback_region_id,
            "budget_status": self.budget_status,
            "alignment_status": self.alignment_status,
            "roi_status": self.roi_status,
            "recommendation": self.recommendation,
            "automation_ready": self.automation_ready,
            "message": self.message,
            "expanded_roi": self.expanded_roi.to_dict() if self.expanded_roi else None,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class UiDetectionRoiReport:
    results: tuple[UiDetectionRoiResult, ...]

    @property
    def automation_ready(self) -> bool:
        return bool(self.results) and all(result.automation_ready for result in self.results)

    def status_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for result in self.results:
            counts[result.roi_status] = counts.get(result.roi_status, 0) + 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "automation_ready": self.automation_ready,
            "status_counts": self.status_counts(),
            "results": [result.to_dict() for result in self.results],
        }


@dataclass(slots=True)
class UiDetectionRoiChecker:
    alignment_checker: UiDetectionAlignmentChecker | None = None
    budget_checker: UiDetectionBudgetChecker | None = None
    template_base_dir: Path | str = Path("assets/templates/fc_online")
    budget_limit: int = 50_000
    accepted_fallback_target_ids: tuple[str, ...] = ()
    expansion_pixel_padding: int = DEFAULT_EXPANSION_PIXEL_PADDING
    expansion_ratio: float = DEFAULT_EXPANSION_RATIO
    expansion_max_padding: int = DEFAULT_EXPANSION_MAX_PADDING
    region_loader: RegionConfigLoader = field(default_factory=RegionConfigLoader)

    def __post_init__(self) -> None:
        self.template_base_dir = Path(self.template_base_dir)
        self.accepted_fallback_target_ids = tuple(self.accepted_fallback_target_ids)
        if self.expansion_pixel_padding < 0:
            raise ValueError("expansion_pixel_padding must be non-negative.")
        if not 0.0 <= self.expansion_ratio <= 1.0:
            raise ValueError("expansion_ratio must be between 0.0 and 1.0.")
        if self.expansion_max_padding < 0:
            raise ValueError("expansion_max_padding must be non-negative.")
        if self.alignment_checker is None:
            self.alignment_checker = UiDetectionAlignmentChecker(
                template_base_dir=self.template_base_dir,
                diagnostic_budget=self.budget_limit,
            )
        if self.budget_checker is None:
            self.budget_checker = UiDetectionBudgetChecker(
                template_base_dir=self.template_base_dir,
                budget_limit=self.budget_limit,
                skip_over_budget=True,
            )

    def check(
        self,
        regions: dict[str, SafeRegion] | RegionGuard | Path | str,
        *,
        targets: tuple[UiDetectionTarget, ...] | None = None,
        alignment_report: UiDetectionAlignmentReport | None = None,
        budget_report: UiDetectionBudgetReport | None = None,
    ) -> UiDetectionRoiReport:
        selected_alignment_report = alignment_report or self.alignment_checker.check(
            regions,
            targets=targets,
        )
        selected_budget_report = budget_report or self.budget_checker.check(
            regions,
            targets=targets,
            alignment_report=selected_alignment_report,
        )
        alignment_by_key = {
            (result.target_id, result.template_filename): result
            for result in selected_alignment_report.results
        }
        results: list[UiDetectionRoiResult] = []
        for budget_result in selected_budget_report.results:
            if budget_result.target_id in FUTURE_POPUP_TARGETS:
                continue
            key = (budget_result.target_id, budget_result.template_filename)
            alignment_result = alignment_by_key.get(key)
            if alignment_result is None:
                results.append(_not_ready_without_alignment(budget_result))
                continue
            results.append(self._classify(alignment_result, budget_result))
        return UiDetectionRoiReport(results=tuple(results))

    def _classify(
        self,
        alignment: UiDetectionAlignmentResult,
        budget: UiDetectionBudgetResult,
    ) -> UiDetectionRoiResult:
        expanded_roi = self._build_expanded_roi(alignment)
        fallback_used = (
            alignment.fallback_region_id is not None
            and alignment.recommended_region_id == alignment.fallback_region_id
        )
        if alignment.status == "blocked" or budget.selected_region_id is None:
            return _roi_result(
                alignment=alignment,
                budget=budget,
                roi_status=NOT_READY,
                automation_ready=False,
                recommendation="No usable constrained search region is available.",
                message="Target is not ready for diagnostics or future automation-facing detection.",
                expanded_roi=expanded_roi,
            )

        if alignment.status == "fallback_recommended" and expanded_roi and expanded_roi.template_fits:
            expanded_cost = expanded_roi.estimated_cost
            if expanded_cost is not None and expanded_cost <= self.budget_limit:
                return _roi_result(
                    alignment=alignment,
                    budget=budget,
                    roi_status=EXPANDED_ROI_READY,
                    automation_ready=True,
                    recommendation=(
                        "Manual crop mismatch is resolved by an expanded primary ROI "
                        "that remains parent-clamped and within budget."
                    ),
                    message="Expanded primary ROI can contain the template without using the full fallback region.",
                    expanded_roi=expanded_roi,
                )

        if budget.budget_status == "skipped_by_budget":
            recommendation = "Keep this target diagnostic-only until a tighter ROI is available."
            if fallback_used:
                recommendation = (
                    "Fallback parent region is required and exceeds the diagnostic budget; "
                    "define a tighter ROI or template before automation-facing use."
                )
            return _roi_result(
                alignment=alignment,
                budget=budget,
                roi_status=DIAGNOSTIC_ONLY_ROI,
                automation_ready=False,
                recommendation=recommendation,
                message="Search is explicitly diagnostic-only because it is skipped by budget.",
                expanded_roi=expanded_roi,
            )

        if budget.budget_status == "review_needed" or alignment.status == "review_needed":
            return _roi_result(
                alignment=alignment,
                budget=budget,
                roi_status=NEEDS_MANUAL_REVIEW,
                automation_ready=False,
                recommendation=(
                    "Review the selected region, template size, or future downsample strategy "
                    "before using this target beyond diagnostics."
                ),
                message="Large or uncertain ROI requires manual review.",
                expanded_roi=expanded_roi,
            )

        if budget.budget_status == "over_budget":
            return _roi_result(
                alignment=alignment,
                budget=budget,
                roi_status=NEEDS_MANUAL_REVIEW,
                automation_ready=False,
                recommendation="Reduce the selected ROI or accept a dedicated diagnostic-only path.",
                message="Search exceeds the diagnostic budget.",
                expanded_roi=expanded_roi,
            )

        if fallback_used and alignment.target_id not in self.accepted_fallback_target_ids:
            return _roi_result(
                alignment=alignment,
                budget=budget,
                roi_status=FALLBACK_ROI_REQUIRED,
                automation_ready=False,
                recommendation=(
                    "Fallback region is usable for diagnostics, but this target needs an "
                    "explicitly accepted tighter ROI before automation-facing use."
                ),
                message="Fallback-based ROI is not automatically automation-ready.",
                expanded_roi=expanded_roi,
            )

        if budget.budget_status in {"within_budget", "near_budget"} and alignment.status in {
            "ok",
            "fallback_recommended",
        }:
            return _roi_result(
                alignment=alignment,
                budget=budget,
                roi_status=AUTOMATION_READY_ROI,
                automation_ready=True,
                recommendation="ROI is constrained and within the diagnostic budget.",
                message="Target ROI is ready for offline diagnostics and future guarded use.",
                expanded_roi=expanded_roi,
            )

        return _roi_result(
            alignment=alignment,
            budget=budget,
            roi_status=NOT_READY,
            automation_ready=False,
            recommendation="Review alignment and budget status before using this target.",
            message="ROI status could not be promoted to a ready state.",
            expanded_roi=expanded_roi,
        )

    def _build_expanded_roi(
        self,
        alignment: UiDetectionAlignmentResult,
    ) -> ExpandedRoi | None:
        primary = alignment.primary_region
        if primary is None or alignment.template_width is None or alignment.template_height is None:
            return None
        parent = alignment.fallback_region
        ratio_padding_x = ceil(primary.width * self.expansion_ratio)
        ratio_padding_y = ceil(primary.height * self.expansion_ratio)
        padding_x = min(
            max(self.expansion_pixel_padding, ratio_padding_x),
            self.expansion_max_padding,
        )
        padding_y = min(
            max(self.expansion_pixel_padding, ratio_padding_y),
            self.expansion_max_padding,
        )
        expanded = _ExpandedBounds(
            x=primary.x - padding_x,
            y=primary.y - padding_y,
            width=primary.width + (padding_x * 2),
            height=primary.height + (padding_y * 2),
        )
        parent_clamped = False
        parent_contains_primary = parent is not None and _contains(parent, primary)
        if parent is not None:
            if parent_contains_primary:
                expanded = _clamp_to_parent(expanded, parent)
                parent_clamped = True
                fallback_parent_required = False
                message = f"Expanded primary ROI is clamped inside parent region {parent.region_id!r}."
            else:
                fallback_parent_required = True
                message = (
                    f"Parent/fallback region {parent.region_id!r} does not contain primary "
                    f"region {primary.region_id!r}; full fallback review is still required."
                )
        else:
            fallback_parent_required = False
            message = "Expanded primary ROI has no parent clamp; it remains local to the primary region."

        template_fits = (
            alignment.template_width <= expanded.width
            and alignment.template_height <= expanded.height
            and not fallback_parent_required
        )
        estimated_cost = (
            _search_positions(alignment.template_width, alignment.template_height, expanded.width, expanded.height)
            if template_fits
            else None
        )
        return ExpandedRoi(
            original_region_id=primary.region_id,
            parent_region_id=parent.region_id if parent else None,
            pixel_padding=self.expansion_pixel_padding,
            ratio_padding_x=ratio_padding_x,
            ratio_padding_y=ratio_padding_y,
            effective_padding_x=padding_x,
            effective_padding_y=padding_y,
            x=expanded.x,
            y=expanded.y,
            width=expanded.width,
            height=expanded.height,
            template_fits=template_fits,
            parent_clamped=parent_clamped,
            fallback_parent_required=fallback_parent_required,
            estimated_cost=estimated_cost,
            message=message,
        )


@dataclass(frozen=True, slots=True)
class _ExpandedBounds:
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height


def _roi_result(
    *,
    alignment: UiDetectionAlignmentResult,
    budget: UiDetectionBudgetResult,
    roi_status: str,
    automation_ready: bool,
    recommendation: str,
    message: str,
    expanded_roi: ExpandedRoi | None = None,
) -> UiDetectionRoiResult:
    return UiDetectionRoiResult(
        target_id=alignment.target_id,
        template_filename=alignment.template_filename,
        primary_region_id=alignment.primary_region_id,
        selected_region_id=budget.selected_region_id,
        fallback_region_id=alignment.fallback_region_id,
        budget_status=budget.budget_status,
        alignment_status=alignment.status,
        roi_status=roi_status,
        recommendation=recommendation,
        automation_ready=automation_ready,
        message=message,
        expanded_roi=expanded_roi,
        metadata={
            "alignment_message": alignment.message,
            "budget_recommendation": budget.recommendation,
            "estimated_cost": budget.estimated_cost,
            "budget_limit": budget.budget_limit,
        },
    )


def _not_ready_without_alignment(budget: UiDetectionBudgetResult) -> UiDetectionRoiResult:
    return UiDetectionRoiResult(
        target_id=budget.target_id,
        template_filename=budget.template_filename,
        primary_region_id="-",
        selected_region_id=budget.selected_region_id,
        fallback_region_id=None,
        budget_status=budget.budget_status,
        alignment_status="missing",
        roi_status=NOT_READY,
        recommendation="Alignment data is required before ROI readiness can be evaluated.",
        automation_ready=False,
        message="Budget result has no matching alignment result.",
        metadata={"budget": budget.to_dict()},
    )


def _contains(parent: RegionAlignmentDimensions, child: RegionAlignmentDimensions) -> bool:
    return (
        parent.x <= child.x
        and parent.y <= child.y
        and parent.x + parent.width >= child.x + child.width
        and parent.y + parent.height >= child.y + child.height
    )


def _clamp_to_parent(bounds: _ExpandedBounds, parent: RegionAlignmentDimensions) -> _ExpandedBounds:
    left = max(bounds.x, parent.x)
    top = max(bounds.y, parent.y)
    right = min(bounds.right, parent.x + parent.width)
    bottom = min(bounds.bottom, parent.y + parent.height)
    return _ExpandedBounds(
        x=left,
        y=top,
        width=max(1, right - left),
        height=max(1, bottom - top),
    )


def _search_positions(template_width: int, template_height: int, region_width: int, region_height: int) -> int:
    if template_width > region_width or template_height > region_height:
        return 0
    return (region_width - template_width + 1) * (region_height - template_height + 1)
