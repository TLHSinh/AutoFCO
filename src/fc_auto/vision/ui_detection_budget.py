from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.region_guard import RegionGuard, SafeRegion
from fc_auto.vision.ui_detection_alignment import (
    UiDetectionAlignmentChecker,
    UiDetectionAlignmentReport,
    UiDetectionAlignmentResult,
)
from fc_auto.vision.ui_detector_scope import UiDetectionTarget


DEFAULT_DIAGNOSTIC_SEARCH_BUDGET = 50_000
DEFAULT_NEAR_BUDGET_RATIO = 0.80


@dataclass(frozen=True, slots=True)
class UiDetectionBudgetResult:
    target_id: str
    template_filename: str
    template_width: int | None
    template_height: int | None
    selected_region_id: str | None
    selected_region_width: int | None
    selected_region_height: int | None
    estimated_cost: int | None
    budget_limit: int
    budget_status: str
    recommendation: str
    should_skip: bool
    alignment_status: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.budget_limit < 1:
            raise ValueError("budget_limit must be greater than zero.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "template_filename": self.template_filename,
            "template_width": self.template_width,
            "template_height": self.template_height,
            "selected_region_id": self.selected_region_id,
            "selected_region_width": self.selected_region_width,
            "selected_region_height": self.selected_region_height,
            "estimated_cost": self.estimated_cost,
            "budget_limit": self.budget_limit,
            "budget_status": self.budget_status,
            "recommendation": self.recommendation,
            "should_skip": self.should_skip,
            "alignment_status": self.alignment_status,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class UiDetectionBudgetReport:
    results: tuple[UiDetectionBudgetResult, ...]
    budget_limit: int
    near_budget_ratio: float

    def status_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for result in self.results:
            counts[result.budget_status] = counts.get(result.budget_status, 0) + 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "budget_limit": self.budget_limit,
            "near_budget_ratio": self.near_budget_ratio,
            "status_counts": self.status_counts(),
            "results": [result.to_dict() for result in self.results],
        }


@dataclass(slots=True)
class UiDetectionBudgetChecker:
    budget_limit: int = DEFAULT_DIAGNOSTIC_SEARCH_BUDGET
    near_budget_ratio: float = DEFAULT_NEAR_BUDGET_RATIO
    skip_over_budget: bool = False
    review_window_targets: bool = True
    alignment_checker: UiDetectionAlignmentChecker | None = None
    template_base_dir: Path | str = Path("assets/templates/fc_online")
    region_loader: RegionConfigLoader = field(default_factory=RegionConfigLoader)

    def __post_init__(self) -> None:
        if self.budget_limit < 1:
            raise ValueError("budget_limit must be greater than zero.")
        if not 0.0 < self.near_budget_ratio <= 1.0:
            raise ValueError("near_budget_ratio must be greater than zero and at most one.")
        self.template_base_dir = Path(self.template_base_dir)
        if self.alignment_checker is None:
            self.alignment_checker = UiDetectionAlignmentChecker(
                template_base_dir=self.template_base_dir,
                diagnostic_budget=self.budget_limit,
            )

    def check(
        self,
        regions: dict[str, SafeRegion] | RegionGuard | Path | str,
        *,
        targets: tuple[UiDetectionTarget, ...] | None = None,
        alignment_report: UiDetectionAlignmentReport | None = None,
    ) -> UiDetectionBudgetReport:
        report = alignment_report or self.alignment_checker.check(regions, targets=targets)
        return UiDetectionBudgetReport(
            results=tuple(self._result_from_alignment(result) for result in report.results),
            budget_limit=self.budget_limit,
            near_budget_ratio=self.near_budget_ratio,
        )

    def _result_from_alignment(
        self,
        alignment: UiDetectionAlignmentResult,
    ) -> UiDetectionBudgetResult:
        selected_region = alignment.fallback_region or alignment.primary_region
        cost = alignment.search_position_count
        selected_width = selected_region.width if selected_region else None
        selected_height = selected_region.height if selected_region else None
        selected_region_id = alignment.recommended_region_id

        if cost is None or selected_region_id is None:
            status = "review_needed"
            should_skip = True
            recommendation = "No usable search region was selected; review template and region mapping."
        elif cost <= int(self.budget_limit * self.near_budget_ratio):
            status = "within_budget"
            should_skip = False
            recommendation = "Search cost is within the diagnostic budget."
        elif cost <= self.budget_limit:
            status = "near_budget"
            should_skip = False
            recommendation = "Search cost is near the diagnostic budget; keep region constrained."
        elif self.review_window_targets and alignment.target_id.endswith("_window"):
            status = "review_needed"
            should_skip = self.skip_over_budget
            recommendation = (
                "Large window search exceeds the diagnostic budget; use a tighter supplied "
                "region or a future downsample strategy."
            )
        elif self.skip_over_budget:
            status = "skipped_by_budget"
            should_skip = True
            recommendation = "Search exceeds the diagnostic budget and should be skipped by diagnostics."
        else:
            status = "over_budget"
            should_skip = False
            recommendation = "Search exceeds the diagnostic budget; review region size or template crop."

        return UiDetectionBudgetResult(
            target_id=alignment.target_id,
            template_filename=alignment.template_filename,
            template_width=alignment.template_width,
            template_height=alignment.template_height,
            selected_region_id=selected_region_id,
            selected_region_width=selected_width,
            selected_region_height=selected_height,
            estimated_cost=cost,
            budget_limit=self.budget_limit,
            budget_status=status,
            recommendation=recommendation,
            should_skip=should_skip,
            alignment_status=alignment.status,
            metadata={
                "alignment_message": alignment.message,
                "alignment_metadata": deepcopy(alignment.metadata),
            },
        )
