from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fc_auto.domain.errors import SafetyGuardError, TemplateMatcherError, UIDetectorError
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.region_guard import RegionGuard, SafeRegion
from fc_auto.vision.template_matcher import (
    PixelMatrix,
    SearchRegion,
    TemplateImage,
    TemplateMatcher,
)
from fc_auto.vision.ui_detector_scope import (
    FUTURE_POPUP_TARGETS,
    POPUP_DETECTION_IN_SCOPE,
    UiDetectionTarget,
    default_ui_detection_targets,
)


@dataclass(frozen=True, slots=True)
class UIDetectionResult:
    target_id: str
    template_name: str | None
    region_id: str | None
    matched: bool
    score: float | None
    threshold: float
    x: int | None = None
    y: int | None = None
    width: int | None = None
    height: int | None = None
    center_x: int | None = None
    center_y: int | None = None
    search_region: SearchRegion | None = None
    reason: str = "not_evaluated"
    message: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _normalize_required(self.target_id, "target_id"))
        if self.template_name is not None:
            object.__setattr__(self, "template_name", _normalize_required(self.template_name, "template_name"))
        if self.region_id is not None:
            object.__setattr__(self, "region_id", _normalize_required(self.region_id, "region_id"))
        if not isinstance(self.matched, bool):
            raise UIDetectorError("UIDetectionResult matched must be a boolean.")
        _validate_threshold(self.threshold)
        if self.score is not None and not 0.0 <= self.score <= 1.0:
            raise UIDetectorError("UIDetectionResult score must be between 0.0 and 1.0.")
        object.__setattr__(self, "reason", _normalize_required(self.reason, "reason"))
        object.__setattr__(self, "message", self.message.strip())
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "template_name": self.template_name,
            "region_id": self.region_id,
            "matched": self.matched,
            "score": self.score,
            "threshold": self.threshold,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "center_x": self.center_x,
            "center_y": self.center_y,
            "search_region": self.search_region.to_dict() if self.search_region else None,
            "reason": self.reason,
            "message": self.message,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class UIDetector:
    matcher: TemplateMatcher = field(default_factory=TemplateMatcher)
    targets: tuple[UiDetectionTarget, ...] = field(default_factory=default_ui_detection_targets)
    region_loader: RegionConfigLoader = field(default_factory=RegionConfigLoader)
    _target_map: dict[str, UiDetectionTarget] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if POPUP_DETECTION_IN_SCOPE:
            raise UIDetectorError("Popup detection must remain out of scope for this detector foundation.")
        self.targets = tuple(self.targets)
        self._target_map = self._build_target_map(self.targets)

    def detect(
        self,
        target_id: str,
        target_image: Path | str | PixelMatrix | object,
        regions: Mapping[str, SafeRegion] | RegionGuard | Path | str,
        *,
        threshold: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> UIDetectionResult:
        clean_target_id = _normalize_required(target_id, "target_id")
        if clean_target_id in FUTURE_POPUP_TARGETS:
            raise UIDetectorError(f"Popup detection target {clean_target_id!r} is future/out of scope.")
        target = self._get_target(clean_target_id)
        region_guard = self._normalize_region_guard(regions)
        threshold_value = self.matcher.default_threshold if threshold is None else float(threshold)
        _validate_threshold(threshold_value)

        best_result: UIDetectionResult | None = None
        for template_name, primary_region_id in self._evidence_pairs(target):
            result = self._detect_one_evidence(
                target=target,
                target_image=target_image,
                region_guard=region_guard,
                template_name=template_name,
                primary_region_id=primary_region_id,
                threshold=threshold_value,
                metadata=metadata,
            )
            if result.matched:
                return result
            if best_result is None or _result_score(result) > _result_score(best_result):
                best_result = result

        if best_result is None:
            raise UIDetectorError(f"UI detection target {clean_target_id!r} has no template evidence.")
        return best_result

    def detect_all(
        self,
        target_image: Path | str | PixelMatrix | object,
        regions: Mapping[str, SafeRegion] | RegionGuard | Path | str,
        *,
        threshold: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> tuple[UIDetectionResult, ...]:
        region_guard = self._normalize_region_guard(regions)
        return tuple(
            self.detect(
                target.target_id,
                target_image,
                region_guard,
                threshold=threshold,
                metadata=metadata,
            )
            for target in self.targets
        )

    def _detect_one_evidence(
        self,
        *,
        target: UiDetectionTarget,
        target_image: Path | str | PixelMatrix | object,
        region_guard: RegionGuard,
        template_name: str,
        primary_region_id: str,
        threshold: float,
        metadata: dict[str, Any] | None,
    ) -> UIDetectionResult:
        template = self._load_template(template_name)
        search_region, used_fallback = self._select_search_region(
            target=target,
            template=template,
            region_guard=region_guard,
            primary_region_id=primary_region_id,
        )
        result_metadata = self._build_match_metadata(
            target=target,
            template=template,
            primary_region_id=primary_region_id,
            search_region=search_region,
            used_fallback=used_fallback,
            metadata=metadata,
        )
        try:
            match_result = self.matcher.match(
                target_image,
                template,
                threshold=threshold,
                search_region=search_region,
                metadata=result_metadata,
            )
        except TemplateMatcherError as exc:
            raise UIDetectorError(
                f"UI detection target {target.target_id!r} could not be evaluated: {exc}"
            ) from exc

        reason = "matched" if match_result.matched else "not_matched"
        if match_result.matched:
            message = f"UI target {target.target_id!r} matched in region {search_region.region_id!r}."
        else:
            message = (
                f"UI target {target.target_id!r} did not meet threshold "
                f"{threshold:.3f} in region {search_region.region_id!r}."
            )
        return UIDetectionResult(
            target_id=target.target_id,
            template_name=match_result.template_name,
            region_id=search_region.region_id,
            matched=match_result.matched,
            score=match_result.score,
            threshold=match_result.threshold,
            x=match_result.x,
            y=match_result.y,
            width=match_result.width,
            height=match_result.height,
            center_x=match_result.center_x,
            center_y=match_result.center_y,
            search_region=match_result.search_region,
            reason=reason,
            message=message,
            metadata=match_result.metadata,
        )

    def _select_search_region(
        self,
        *,
        target: UiDetectionTarget,
        template: TemplateImage,
        region_guard: RegionGuard,
        primary_region_id: str,
    ) -> tuple[SearchRegion, bool]:
        primary_region = self._get_region(region_guard, primary_region_id)
        if _template_fits_region(template, primary_region):
            return _search_region_from_safe_region(primary_region), False

        for fallback_region_id in target.fallback_region_ids:
            fallback_region = self._get_region(region_guard, fallback_region_id)
            if _template_fits_region(template, fallback_region):
                return _search_region_from_safe_region(fallback_region), True

        fallback_text = ", ".join(target.fallback_region_ids) or "none configured"
        raise UIDetectorError(
            f"Template {template.name!r} is larger than primary region {primary_region_id!r} "
            f"and no usable fallback region is available ({fallback_text})."
        )

    def _load_template(self, template_name: str) -> TemplateImage:
        try:
            return self.matcher.load_template(template_name)
        except TemplateMatcherError as exc:
            raise UIDetectorError(f"Template {template_name!r} could not be loaded: {exc}") from exc

    def _get_target(self, target_id: str) -> UiDetectionTarget:
        try:
            return self._target_map[target_id]
        except KeyError as exc:
            raise UIDetectorError(f"Unknown UI detection target {target_id!r}.") from exc

    def _get_region(self, region_guard: RegionGuard, region_id: str) -> SafeRegion:
        try:
            return region_guard.get_region(region_id)
        except SafetyGuardError as exc:
            raise UIDetectorError(f"Region {region_id!r} is not configured for UI detection.") from exc

    def _normalize_region_guard(
        self,
        regions: Mapping[str, SafeRegion] | RegionGuard | Path | str,
    ) -> RegionGuard:
        if isinstance(regions, RegionGuard):
            return regions
        if isinstance(regions, (str, Path)):
            try:
                return self.region_loader.load_guard_from_path(regions)
            except Exception as exc:
                raise UIDetectorError(f"Region config could not be loaded: {regions}.") from exc
        try:
            return RegionGuard(regions)
        except SafetyGuardError as exc:
            raise UIDetectorError(f"Regions are invalid for UI detection: {exc}") from exc

    def _evidence_pairs(self, target: UiDetectionTarget) -> tuple[tuple[str, str], ...]:
        if len(target.template_filenames) == len(target.search_region_ids):
            return tuple(zip(target.template_filenames, target.search_region_ids, strict=True))
        if len(target.template_filenames) == 1:
            return tuple(
                (target.template_filenames[0], region_id)
                for region_id in target.search_region_ids
            )
        raise UIDetectorError(
            f"UI detection target {target.target_id!r} has incompatible template and region evidence."
        )

    def _build_match_metadata(
        self,
        *,
        target: UiDetectionTarget,
        template: TemplateImage,
        primary_region_id: str,
        search_region: SearchRegion,
        used_fallback: bool,
        metadata: dict[str, Any] | None,
    ) -> dict[str, Any]:
        result = deepcopy(metadata) if metadata is not None else {}
        result["ui_detection_target"] = target.to_dict()
        result["primary_region_id"] = primary_region_id
        result["region_id_used"] = search_region.region_id
        result["used_fallback_region"] = used_fallback
        result["template"] = template.to_dict()
        return result

    def _build_target_map(
        self,
        targets: tuple[UiDetectionTarget, ...],
    ) -> dict[str, UiDetectionTarget]:
        target_map: dict[str, UiDetectionTarget] = {}
        for target in targets:
            if target.target_id in target_map:
                raise UIDetectorError(f"Duplicate UI detection target {target.target_id!r}.")
            if target.target_id in FUTURE_POPUP_TARGETS:
                raise UIDetectorError(f"Popup detection target {target.target_id!r} is future/out of scope.")
            target_map[target.target_id] = target
        if not target_map:
            raise UIDetectorError("At least one UI detection target is required.")
        return target_map


def _search_region_from_safe_region(region: SafeRegion) -> SearchRegion:
    return SearchRegion(
        x=region.x,
        y=region.y,
        width=region.width,
        height=region.height,
        region_id=region.region_id,
    )


def _template_fits_region(template: TemplateImage, region: SafeRegion) -> bool:
    return template.width <= region.width and template.height <= region.height


def _result_score(result: UIDetectionResult) -> float:
    return result.score if result.score is not None else -1.0


def _normalize_required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise UIDetectorError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _validate_threshold(threshold: float) -> None:
    if not isinstance(threshold, (float, int)) or isinstance(threshold, bool):
        raise UIDetectorError("UI detection threshold must be numeric.")
    if not 0.0 <= float(threshold) <= 1.0:
        raise UIDetectorError("UI detection threshold must be between 0.0 and 1.0.")
