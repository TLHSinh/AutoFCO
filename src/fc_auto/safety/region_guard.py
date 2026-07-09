from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from fc_auto.domain.errors import SafetyGuardError
from fc_auto.domain.value_objects import Region
from fc_auto.safety.safety_policy import SafetyDecision, SafetyDecisionCode


@dataclass(frozen=True, slots=True)
class SafeRegion:
    region_id: str
    x: int
    y: int
    width: int
    height: int
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.region_id, str) or not self.region_id.strip():
            raise SafetyGuardError("SafeRegion region_id is required.")
        if not all(isinstance(value, int) and not isinstance(value, bool) for value in (self.x, self.y, self.width, self.height)):
            raise SafetyGuardError("SafeRegion coordinates and size must be integers.")
        if self.x < 0 or self.y < 0:
            raise SafetyGuardError("SafeRegion x and y must be non-negative.")
        if self.width < 1 or self.height < 1:
            raise SafetyGuardError("SafeRegion width and height must be greater than zero.")
        object.__setattr__(self, "region_id", self.region_id.strip())
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @classmethod
    def from_region(cls, region: Region) -> SafeRegion:
        return cls(
            region_id=region.name,
            x=region.x,
            y=region.y,
            width=region.width,
            height=region.height,
        )

    @classmethod
    def from_mapping(cls, region_id: str, data: Mapping[str, Any]) -> SafeRegion:
        try:
            return cls(
                region_id=region_id,
                x=data["x"],
                y=data["y"],
                width=data["width"],
                height=data["height"],
                metadata=dict(data.get("metadata", {})),
            )
        except KeyError as exc:
            raise SafetyGuardError(f"Region {region_id!r} is missing {exc.args[0]!r}.") from exc

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def contains_point(self, x: int, y: int) -> bool:
        return self.x <= x < self.right and self.y <= y < self.bottom

    def to_dict(self) -> dict[str, Any]:
        return {
            "region_id": self.region_id,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class RegionGuard:
    regions: Mapping[str, SafeRegion | Region | Mapping[str, Any]] | Iterable[SafeRegion | Region] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.regions = self._normalize_regions(self.regions)

    def check_point(
        self,
        region_id: str | None,
        x: int | None,
        y: int | None,
        *,
        action_type: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SafetyDecision:
        if not isinstance(region_id, str) or not region_id.strip():
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.REGION_MISSING,
                message="Region ID is required for guarded point checks.",
                action_type=action_type,
                metadata=metadata,
            )
        clean_region_id = region_id.strip()
        if x is None or y is None:
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.POINT_MISSING,
                message="Point coordinates are required for guarded point checks.",
                action_type=action_type,
                region_id=clean_region_id,
                metadata=metadata,
            )
        if not self._is_valid_coordinate(x) or not self._is_valid_coordinate(y):
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.POINT_MISSING,
                message="Point coordinates must be non-negative integers.",
                action_type=action_type,
                region_id=clean_region_id,
                metadata=metadata,
            )

        region = self.regions.get(clean_region_id)
        if region is None:
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.REGION_MISSING,
                message=f"Region {clean_region_id!r} is not configured.",
                action_type=action_type,
                region_id=clean_region_id,
                metadata=metadata,
            )

        if not region.contains_point(x, y):
            return SafetyDecision.block(
                reason_code=SafetyDecisionCode.POINT_OUTSIDE_REGION,
                message=f"Point ({x}, {y}) is outside region {clean_region_id!r}.",
                action_type=action_type,
                region_id=clean_region_id,
                metadata=metadata,
            )

        return SafetyDecision.allow(
            action_type=action_type or "point_check",
            region_id=clean_region_id,
            message=f"Point ({x}, {y}) is inside region {clean_region_id!r}.",
            metadata=metadata,
        )

    def has_region(self, region_id: str) -> bool:
        return region_id in self.regions

    def get_region(self, region_id: str) -> SafeRegion:
        try:
            return self.regions[region_id]
        except KeyError as exc:
            raise SafetyGuardError(f"Region {region_id!r} is not configured.") from exc

    def to_dict(self) -> dict[str, Any]:
        return {region_id: region.to_dict() for region_id, region in self.regions.items()}

    def _normalize_regions(
        self,
        regions: Mapping[str, SafeRegion | Region | Mapping[str, Any]] | Iterable[SafeRegion | Region],
    ) -> dict[str, SafeRegion]:
        normalized: dict[str, SafeRegion] = {}
        if isinstance(regions, Mapping):
            for region_id, region in regions.items():
                safe_region = self._normalize_region(region_id, region)
                normalized[safe_region.region_id] = safe_region
            return normalized

        for region in regions:
            safe_region = self._normalize_region(None, region)
            normalized[safe_region.region_id] = safe_region
        return normalized

    def _normalize_region(
        self,
        region_id: str | None,
        region: SafeRegion | Region | Mapping[str, Any],
    ) -> SafeRegion:
        if isinstance(region, SafeRegion):
            return region
        if isinstance(region, Region):
            return SafeRegion.from_region(region)
        if isinstance(region, Mapping):
            if region_id is None:
                raw_region_id = region.get("region_id") or region.get("name")
                if not isinstance(raw_region_id, str):
                    raise SafetyGuardError("Region mappings require a region_id or name.")
                region_id = raw_region_id
            return SafeRegion.from_mapping(region_id, region)
        raise SafetyGuardError(f"Unsupported region definition: {type(region).__name__}.")

    def _is_valid_coordinate(self, value: int) -> bool:
        return isinstance(value, int) and not isinstance(value, bool) and value >= 0
