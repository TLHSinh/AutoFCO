from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from fc_auto.domain.errors import (
    ActionRegionMapError,
    ActionRequestBuildError,
    SafetyGuardError,
)
from fc_auto.safety.action_region_map import (
    ActionRegionMapping,
    SemanticActionRegionMapper,
)
from fc_auto.safety.region_guard import RegionGuard, SafeRegion


CLICK_ACTION_TYPES = frozenset({"click"})
SUPPORTED_ACTION_TYPES = frozenset({"click", "ocr", "vision"})


@dataclass(frozen=True, slots=True)
class ActionPoint:
    x: int
    y: int

    def __post_init__(self) -> None:
        if not _is_non_negative_int(self.x) or not _is_non_negative_int(self.y):
            raise ActionRequestBuildError("Action point coordinates must be non-negative integers.")

    def to_dict(self) -> dict[str, int]:
        return {"x": self.x, "y": self.y}


@dataclass(frozen=True, slots=True)
class ActionRegionBounds:
    x: int
    y: int
    width: int
    height: int

    @classmethod
    def from_region(cls, region: SafeRegion) -> ActionRegionBounds:
        return cls(x=region.x, y=region.y, width=region.width, height=region.height)

    def to_dict(self) -> dict[str, int]:
        return {
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
        }


@dataclass(frozen=True, slots=True)
class SemanticActionRequest:
    semantic_action: str
    action_type: str
    workflow_type: str | None
    region_id: str
    region_name: str | None
    bounds: ActionRegionBounds
    click_point: ActionPoint | None = None
    dry_run: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "semantic_action", _normalize_required(self.semantic_action, "semantic_action"))
        object.__setattr__(self, "action_type", _normalize_action_type(self.action_type))
        object.__setattr__(self, "region_id", _normalize_required(self.region_id, "region_id"))
        if self.workflow_type is not None:
            object.__setattr__(self, "workflow_type", _normalize_required(self.workflow_type, "workflow_type"))
        if self.region_name is not None:
            object.__setattr__(self, "region_name", _normalize_required(self.region_name, "region_name"))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "semantic_action": self.semantic_action,
            "action_type": self.action_type,
            "workflow_type": self.workflow_type,
            "region_id": self.region_id,
            "region_name": self.region_name,
            "bounds": self.bounds.to_dict(),
            "click_point": self.click_point.to_dict() if self.click_point is not None else None,
            "dry_run": self.dry_run,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class SemanticActionRequestBuilder:
    mapper: SemanticActionRegionMapper = field(default_factory=SemanticActionRegionMapper.default)
    dry_run: bool = True
    supported_action_types: frozenset[str] = SUPPORTED_ACTION_TYPES

    def build(
        self,
        semantic_action: str,
        regions: Mapping[str, SafeRegion] | RegionGuard,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> SemanticActionRequest:
        mapping = self._get_mapping(semantic_action)
        action_type = self._validate_action_type(mapping.action_type)
        region = self._resolve_region(mapping, regions)
        click_point = self._build_click_point(mapping, region, action_type)
        request_metadata = self._build_metadata(mapping, region, metadata)

        return SemanticActionRequest(
            semantic_action=mapping.action,
            action_type=action_type,
            workflow_type=mapping.workflow_type,
            region_id=region.region_id,
            region_name=self._region_name(region),
            bounds=ActionRegionBounds.from_region(region),
            click_point=click_point,
            dry_run=self.dry_run,
            metadata=request_metadata,
        )

    def _get_mapping(self, semantic_action: str) -> ActionRegionMapping:
        try:
            return self.mapper.get_mapping(semantic_action)
        except ActionRegionMapError as exc:
            raise ActionRequestBuildError(str(exc)) from exc

    def _resolve_region(
        self,
        mapping: ActionRegionMapping,
        regions: Mapping[str, SafeRegion] | RegionGuard,
    ) -> SafeRegion:
        try:
            return self.mapper.resolve_region(mapping.action, regions)
        except (ActionRegionMapError, SafetyGuardError) as exc:
            raise ActionRequestBuildError(str(exc)) from exc

    def _validate_action_type(self, action_type: str | None) -> str:
        normalized = _normalize_action_type(action_type or "")
        if normalized not in self.supported_action_types:
            raise ActionRequestBuildError(f"Unsupported semantic action type {normalized!r}.")
        return normalized

    def _build_click_point(
        self,
        mapping: ActionRegionMapping,
        region: SafeRegion,
        action_type: str,
    ) -> ActionPoint | None:
        if action_type not in CLICK_ACTION_TYPES:
            return None

        point = (
            self._point_from_mapping(mapping.metadata.get("click_point"), source="mapping metadata")
            or self._point_from_mapping(region.metadata.get("click_point"), source="region metadata")
            or self._center_point(region)
        )
        if not region.contains_point(point.x, point.y):
            raise ActionRequestBuildError(
                f"Click point ({point.x}, {point.y}) is outside region {region.region_id!r}."
            )
        return point

    def _point_from_mapping(self, value: object, *, source: str) -> ActionPoint | None:
        if value is None:
            return None
        if not isinstance(value, Mapping):
            raise ActionRequestBuildError(f"Click point from {source} must be a mapping.")
        try:
            return ActionPoint(x=value["x"], y=value["y"])
        except KeyError as exc:
            raise ActionRequestBuildError(
                f"Click point from {source} is missing {exc.args[0]!r}."
            ) from exc

    def _center_point(self, region: SafeRegion) -> ActionPoint:
        return ActionPoint(
            x=region.x + region.width // 2,
            y=region.y + region.height // 2,
        )

    def _build_metadata(
        self,
        mapping: ActionRegionMapping,
        region: SafeRegion,
        metadata: dict[str, Any] | None,
    ) -> dict[str, Any]:
        request_metadata = deepcopy(metadata) if metadata is not None else {}
        request_metadata["mapping"] = mapping.to_dict()
        request_metadata["region"] = region.to_dict()
        return request_metadata

    def _region_name(self, region: SafeRegion) -> str | None:
        name = region.metadata.get("name")
        return name if isinstance(name, str) and name.strip() else None


def _normalize_required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ActionRequestBuildError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _normalize_action_type(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ActionRequestBuildError("Semantic action type is required.")
    return value.strip().lower()


def _is_non_negative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0
