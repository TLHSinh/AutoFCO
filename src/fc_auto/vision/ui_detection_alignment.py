from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fc_auto.domain.errors import SafetyGuardError, TemplateMatcherError
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.region_guard import RegionGuard, SafeRegion
from fc_auto.vision.template_matcher import TemplateImage, TemplateMatcher
from fc_auto.vision.ui_detector_scope import UiDetectionTarget, default_ui_detection_targets


@dataclass(frozen=True, slots=True)
class RegionAlignmentDimensions:
    region_id: str
    x: int
    y: int
    width: int
    height: int

    @classmethod
    def from_safe_region(cls, region: SafeRegion) -> RegionAlignmentDimensions:
        return cls(
            region_id=region.region_id,
            x=region.x,
            y=region.y,
            width=region.width,
            height=region.height,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "region_id": self.region_id,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
        }


@dataclass(frozen=True, slots=True)
class UiDetectionAlignmentResult:
    target_id: str
    template_filename: str
    template_width: int | None
    template_height: int | None
    primary_region_id: str
    primary_region: RegionAlignmentDimensions | None
    fallback_region_id: str | None
    fallback_region: RegionAlignmentDimensions | None
    recommended_region_id: str | None
    search_position_count: int | None
    diagnostic_budget: int
    status: str
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def exceeds_diagnostic_budget(self) -> bool:
        return (
            self.search_position_count is not None
            and self.search_position_count > self.diagnostic_budget
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "template_filename": self.template_filename,
            "template_width": self.template_width,
            "template_height": self.template_height,
            "primary_region_id": self.primary_region_id,
            "primary_region": self.primary_region.to_dict() if self.primary_region else None,
            "fallback_region_id": self.fallback_region_id,
            "fallback_region": self.fallback_region.to_dict() if self.fallback_region else None,
            "recommended_region_id": self.recommended_region_id,
            "search_position_count": self.search_position_count,
            "diagnostic_budget": self.diagnostic_budget,
            "exceeds_diagnostic_budget": self.exceeds_diagnostic_budget,
            "status": self.status,
            "message": self.message,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class UiDetectionAlignmentReport:
    results: tuple[UiDetectionAlignmentResult, ...]
    diagnostic_budget: int

    @property
    def ready_for_diagnostics(self) -> bool:
        return not any(result.status == "blocked" for result in self.results)

    def status_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for result in self.results:
            counts[result.status] = counts.get(result.status, 0) + 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "ready_for_diagnostics": self.ready_for_diagnostics,
            "diagnostic_budget": self.diagnostic_budget,
            "status_counts": self.status_counts(),
            "results": [result.to_dict() for result in self.results],
        }


@dataclass(slots=True)
class UiDetectionAlignmentChecker:
    template_base_dir: Path | str = Path("assets/templates/fc_online")
    matcher: TemplateMatcher | None = None
    region_loader: RegionConfigLoader = field(default_factory=RegionConfigLoader)
    diagnostic_budget: int = 50_000

    def __post_init__(self) -> None:
        self.template_base_dir = Path(self.template_base_dir)
        if self.matcher is None:
            self.matcher = TemplateMatcher(template_base_dir=self.template_base_dir)
        if self.diagnostic_budget < 1:
            raise ValueError("diagnostic_budget must be greater than zero.")

    def check(
        self,
        regions: Mapping[str, SafeRegion] | RegionGuard | Path | str,
        *,
        targets: tuple[UiDetectionTarget, ...] | None = None,
    ) -> UiDetectionAlignmentReport:
        region_guard = self._normalize_region_guard(regions)
        selected_targets = targets if targets is not None else default_ui_detection_targets()
        results: list[UiDetectionAlignmentResult] = []
        for target in selected_targets:
            for template_filename, primary_region_id in _evidence_pairs(target):
                results.append(
                    self._check_one(
                        target=target,
                        template_filename=template_filename,
                        primary_region_id=primary_region_id,
                        region_guard=region_guard,
                    )
                )
        return UiDetectionAlignmentReport(
            results=tuple(results),
            diagnostic_budget=self.diagnostic_budget,
        )

    def _check_one(
        self,
        *,
        target: UiDetectionTarget,
        template_filename: str,
        primary_region_id: str,
        region_guard: RegionGuard,
    ) -> UiDetectionAlignmentResult:
        try:
            template = self.matcher.load_template(template_filename)
        except TemplateMatcherError as exc:
            return _result(
                target=target,
                template_filename=template_filename,
                template=None,
                primary_region_id=primary_region_id,
                primary_region=None,
                status="blocked",
                message=f"Template cannot be loaded: {exc}",
                diagnostic_budget=self.diagnostic_budget,
            )

        primary_region = _get_region_or_none(region_guard, primary_region_id)
        if primary_region is None:
            return _result(
                target=target,
                template_filename=template_filename,
                template=template,
                primary_region_id=primary_region_id,
                primary_region=None,
                status="blocked",
                message=f"Primary region {primary_region_id!r} is not configured.",
                diagnostic_budget=self.diagnostic_budget,
            )

        if _template_fits_region(template, primary_region):
            positions = _search_positions(template, primary_region)
            status = "review_needed" if positions > self.diagnostic_budget else "ok"
            message = (
                f"Template fits primary region {primary_region_id!r}."
                if status == "ok"
                else (
                    f"Template fits primary region {primary_region_id!r}, but the "
                    f"estimated search size exceeds the diagnostic budget."
                )
            )
            return _result(
                target=target,
                template_filename=template_filename,
                template=template,
                primary_region_id=primary_region_id,
                primary_region=primary_region,
                recommended_region=primary_region,
                search_position_count=positions,
                status=status,
                message=message,
                diagnostic_budget=self.diagnostic_budget,
            )

        fallback_regions = tuple(
            (fallback_id, _get_region_or_none(region_guard, fallback_id))
            for fallback_id in target.fallback_region_ids
        )
        for fallback_id, fallback_region in fallback_regions:
            if fallback_region is not None and _template_fits_region(template, fallback_region):
                positions = _search_positions(template, fallback_region)
                message = (
                    f"Template is larger than primary region {primary_region_id!r}; "
                    f"use fallback region {fallback_id!r}."
                )
                if positions > self.diagnostic_budget:
                    message += " Fallback search size exceeds the diagnostic budget."
                return _result(
                    target=target,
                    template_filename=template_filename,
                    template=template,
                    primary_region_id=primary_region_id,
                    primary_region=primary_region,
                    fallback_region_id=fallback_id,
                    fallback_region=fallback_region,
                    recommended_region=fallback_region,
                    search_position_count=positions,
                    status="fallback_recommended",
                    message=message,
                    diagnostic_budget=self.diagnostic_budget,
                )

        if not target.fallback_region_ids:
            message = (
                f"Template is larger than primary region {primary_region_id!r} "
                "and no fallback region is configured."
            )
        else:
            known_fallbacks = ", ".join(
                fallback_id
                for fallback_id, fallback_region in fallback_regions
                if fallback_region is not None
            ) or "none configured"
            message = (
                f"Template is larger than primary region {primary_region_id!r}; "
                f"no configured fallback can contain it ({known_fallbacks})."
            )
        return _result(
            target=target,
            template_filename=template_filename,
            template=template,
            primary_region_id=primary_region_id,
            primary_region=primary_region,
            status="blocked",
            message=message,
            diagnostic_budget=self.diagnostic_budget,
        )

    def _normalize_region_guard(
        self,
        regions: Mapping[str, SafeRegion] | RegionGuard | Path | str,
    ) -> RegionGuard:
        if isinstance(regions, RegionGuard):
            return regions
        if isinstance(regions, (str, Path)):
            return self.region_loader.load_guard_from_path(regions)
        return RegionGuard(regions)


def _result(
    *,
    target: UiDetectionTarget,
    template_filename: str,
    template: TemplateImage | None,
    primary_region_id: str,
    primary_region: SafeRegion | None,
    status: str,
    message: str,
    diagnostic_budget: int,
    fallback_region_id: str | None = None,
    fallback_region: SafeRegion | None = None,
    recommended_region: SafeRegion | None = None,
    search_position_count: int | None = None,
) -> UiDetectionAlignmentResult:
    return UiDetectionAlignmentResult(
        target_id=target.target_id,
        template_filename=template_filename,
        template_width=template.width if template else None,
        template_height=template.height if template else None,
        primary_region_id=primary_region_id,
        primary_region=RegionAlignmentDimensions.from_safe_region(primary_region)
        if primary_region else None,
        fallback_region_id=fallback_region_id,
        fallback_region=RegionAlignmentDimensions.from_safe_region(fallback_region)
        if fallback_region else None,
        recommended_region_id=recommended_region.region_id if recommended_region else None,
        search_position_count=search_position_count,
        diagnostic_budget=diagnostic_budget,
        status=status,
        message=message,
        metadata={
            "target_type": target.target_type,
            "parent_context": target.parent_context,
            "target_description": target.description,
        },
    )


def _get_region_or_none(region_guard: RegionGuard, region_id: str) -> SafeRegion | None:
    try:
        return region_guard.get_region(region_id)
    except SafetyGuardError:
        return None


def _template_fits_region(template: TemplateImage, region: SafeRegion) -> bool:
    return template.width <= region.width and template.height <= region.height


def _search_positions(template: TemplateImage, region: SafeRegion) -> int:
    return (region.width - template.width + 1) * (region.height - template.height + 1)


def _evidence_pairs(target: UiDetectionTarget) -> tuple[tuple[str, str], ...]:
    if len(target.template_filenames) == len(target.search_region_ids):
        return tuple(zip(target.template_filenames, target.search_region_ids, strict=True))
    if len(target.template_filenames) == 1:
        return tuple((target.template_filenames[0], region_id) for region_id in target.search_region_ids)
    raise ValueError(
        f"UI detection target {target.target_id!r} has incompatible template and region evidence."
    )
