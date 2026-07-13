from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fc_auto.safety.region_guard import SafeRegion


BUY_DYNAMIC_CHILD_REGIONS = ("B02", "B03", "B08")
SELL_DYNAMIC_CHILD_REGIONS = ("S02", "S03", "S08")
FAVORITE_DYNAMIC_CHILD_REGIONS = ("R02", "R03", "R04", "R05")

WORKFLOW_DYNAMIC_REGIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "buy": ("B01", BUY_DYNAMIC_CHILD_REGIONS),
    "sell": ("S01", SELL_DYNAMIC_CHILD_REGIONS),
    "favorite": ("R01", FAVORITE_DYNAMIC_CHILD_REGIONS),
}


class DynamicRegionResolverError(ValueError):
    """Raised when dynamic region resolution cannot safely resolve a region."""


@dataclass(frozen=True, slots=True)
class LiveAnchor:
    anchor_id: str
    x: int
    y: int
    width: int
    height: int
    source: str = "manual"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "anchor_id", _required_text(self.anchor_id, "anchor_id"))
        object.__setattr__(self, "source", _required_text(self.source, "source"))
        _validate_bounds(self.x, self.y, self.width, self.height, label=f"live anchor {self.anchor_id!r}")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @classmethod
    def from_region(cls, region: SafeRegion, *, source: str = "static_reference") -> LiveAnchor:
        return cls(
            anchor_id=region.region_id,
            x=region.x,
            y=region.y,
            width=region.width,
            height=region.height,
            source=source,
            metadata=region.metadata,
        )

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def to_dict(self) -> dict[str, Any]:
        return {
            "anchor_id": self.anchor_id,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "source": self.source,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class ResolvedRegion:
    region_id: str
    parent_region_id: str
    x: int
    y: int
    width: int
    height: int
    scale_x: float
    scale_y: float
    clamped: bool
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "region_id", _required_text(self.region_id, "region_id"))
        object.__setattr__(self, "parent_region_id", _required_text(self.parent_region_id, "parent_region_id"))
        _validate_bounds(self.x, self.y, self.width, self.height, label=f"resolved region {self.region_id!r}")
        if self.scale_x <= 0 or self.scale_y <= 0:
            raise DynamicRegionResolverError("Resolved region scale values must be greater than zero.")
        if not isinstance(self.clamped, bool):
            raise DynamicRegionResolverError("Resolved region clamped must be a boolean.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def to_safe_region(self) -> SafeRegion:
        return SafeRegion(
            region_id=self.region_id,
            x=self.x,
            y=self.y,
            width=self.width,
            height=self.height,
            metadata={
                **deepcopy(self.metadata),
                "dynamic_region": True,
                "reference_parent_region_id": self.parent_region_id,
                "scale_x": self.scale_x,
                "scale_y": self.scale_y,
                "clamped": self.clamped,
            },
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "region_id": self.region_id,
            "parent_region_id": self.parent_region_id,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "scale_x": self.scale_x,
            "scale_y": self.scale_y,
            "clamped": self.clamped,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class DynamicRegionResolutionResult:
    child_region_id: str
    reference_parent: dict[str, Any]
    reference_child: dict[str, Any]
    live_parent: LiveAnchor
    resolved_region: ResolvedRegion
    status: str
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "child_region_id", _required_text(self.child_region_id, "child_region_id"))
        object.__setattr__(self, "reference_parent", deepcopy(self.reference_parent))
        object.__setattr__(self, "reference_child", deepcopy(self.reference_child))
        object.__setattr__(self, "status", _required_text(self.status, "status"))
        object.__setattr__(self, "message", _required_text(self.message, "message"))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "child_region_id": self.child_region_id,
            "reference_parent": deepcopy(self.reference_parent),
            "reference_child": deepcopy(self.reference_child),
            "live_parent": self.live_parent.to_dict(),
            "resolved_region": self.resolved_region.to_dict(),
            "status": self.status,
            "message": self.message,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class DynamicRegionResolutionReport:
    workflow: str
    parent_region_id: str
    live_parent: LiveAnchor
    results: tuple[DynamicRegionResolutionResult, ...]
    success: bool
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "workflow", _required_text(self.workflow, "workflow"))
        object.__setattr__(self, "parent_region_id", _required_text(self.parent_region_id, "parent_region_id"))
        object.__setattr__(self, "results", tuple(self.results))
        if not isinstance(self.success, bool):
            raise DynamicRegionResolverError("Dynamic region resolution report success must be a boolean.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def resolved_safe_regions(self) -> dict[str, SafeRegion]:
        return {result.child_region_id: result.resolved_region.to_safe_region() for result in self.results}

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow": self.workflow,
            "parent_region_id": self.parent_region_id,
            "live_parent": self.live_parent.to_dict(),
            "success": self.success,
            "results": [result.to_dict() for result in self.results],
            "metadata": deepcopy(self.metadata),
        }


class StaticReferenceAnchorStrategy:
    """Use supplied live parent bounds, or the reference parent itself as a safe fallback."""

    def __init__(self, live_parents: Mapping[str, LiveAnchor | SafeRegion | Mapping[str, int]] | None = None) -> None:
        self._live_parents = dict(live_parents or {})

    def resolve(self, reference_parent: SafeRegion) -> LiveAnchor:
        live_parent = self._live_parents.get(reference_parent.region_id)
        if live_parent is None:
            return LiveAnchor.from_region(reference_parent)
        return normalize_live_anchor(reference_parent.region_id, live_parent)


class DynamicRegionResolver:
    def __init__(self, regions: Mapping[str, SafeRegion]) -> None:
        self._regions = dict(regions)

    def resolve_workflow(
        self,
        workflow: str,
        live_parent: LiveAnchor | SafeRegion | Mapping[str, int],
        *,
        child_region_ids: Sequence[str] | None = None,
    ) -> DynamicRegionResolutionReport:
        clean_workflow = workflow.strip().lower() if isinstance(workflow, str) else ""
        if clean_workflow not in WORKFLOW_DYNAMIC_REGIONS:
            raise DynamicRegionResolverError(f"Unsupported dynamic region workflow {workflow!r}.")
        parent_region_id, default_children = WORKFLOW_DYNAMIC_REGIONS[clean_workflow]
        return self.resolve_children(
            parent_region_id,
            tuple(child_region_ids or default_children),
            live_parent,
            workflow=clean_workflow,
        )

    def resolve_children(
        self,
        parent_region_id: str,
        child_region_ids: Sequence[str],
        live_parent: LiveAnchor | SafeRegion | Mapping[str, int],
        *,
        workflow: str = "custom",
    ) -> DynamicRegionResolutionReport:
        reference_parent = self._get_region(parent_region_id)
        normalized_live_parent = normalize_live_anchor(reference_parent.region_id, live_parent)
        results = tuple(
            self.resolve_child(parent_region_id, child_region_id, normalized_live_parent)
            for child_region_id in child_region_ids
        )
        return DynamicRegionResolutionReport(
            workflow=workflow,
            parent_region_id=reference_parent.region_id,
            live_parent=normalized_live_parent,
            results=results,
            success=True,
            metadata={
                "dynamic_regions": True,
                "child_region_ids": tuple(child_region_ids),
                "strategy": normalized_live_parent.source,
            },
        )

    def resolve_child(
        self,
        parent_region_id: str,
        child_region_id: str,
        live_parent: LiveAnchor | SafeRegion | Mapping[str, int],
    ) -> DynamicRegionResolutionResult:
        reference_parent = self._get_region(parent_region_id)
        reference_child = self._get_region(child_region_id)
        if not _contains_region(reference_parent, reference_child):
            raise DynamicRegionResolverError(
                f"Reference child region {reference_child.region_id!r} must be inside parent {reference_parent.region_id!r}."
            )

        normalized_live_parent = normalize_live_anchor(reference_parent.region_id, live_parent)
        scale_x = normalized_live_parent.width / reference_parent.width
        scale_y = normalized_live_parent.height / reference_parent.height
        raw_x = normalized_live_parent.x + round((reference_child.x - reference_parent.x) * scale_x)
        raw_y = normalized_live_parent.y + round((reference_child.y - reference_parent.y) * scale_y)
        raw_width = max(1, round(reference_child.width * scale_x))
        raw_height = max(1, round(reference_child.height * scale_y))
        clamped_x, clamped_y, clamped_width, clamped_height, clamped = _clamp_inside_parent(
            raw_x,
            raw_y,
            raw_width,
            raw_height,
            normalized_live_parent,
        )
        resolved = ResolvedRegion(
            region_id=reference_child.region_id,
            parent_region_id=reference_parent.region_id,
            x=clamped_x,
            y=clamped_y,
            width=clamped_width,
            height=clamped_height,
            scale_x=scale_x,
            scale_y=scale_y,
            clamped=clamped,
            metadata={
                "reference_region": reference_child.to_dict(),
                "live_parent_source": normalized_live_parent.source,
            },
        )
        status = "clamped" if clamped else "resolved"
        message = (
            f"Resolved {reference_child.region_id} from reference parent {reference_parent.region_id} "
            f"to live parent {normalized_live_parent.anchor_id}."
        )
        if clamped:
            message += " Bounds were clamped inside the live parent."
        return DynamicRegionResolutionResult(
            child_region_id=reference_child.region_id,
            reference_parent=reference_parent.to_dict(),
            reference_child=reference_child.to_dict(),
            live_parent=normalized_live_parent,
            resolved_region=resolved,
            status=status,
            message=message,
            metadata={"dynamic_region_resolution": True},
        )

    def _get_region(self, region_id: str) -> SafeRegion:
        clean_region_id = _required_text(region_id, "region_id")
        try:
            return self._regions[clean_region_id]
        except KeyError as exc:
            raise DynamicRegionResolverError(f"Region {clean_region_id!r} is not configured.") from exc


def normalize_live_anchor(
    anchor_id: str,
    value: LiveAnchor | SafeRegion | Mapping[str, int],
    *,
    source: str = "manual",
) -> LiveAnchor:
    if isinstance(value, LiveAnchor):
        return value
    if isinstance(value, SafeRegion):
        return LiveAnchor.from_region(value, source=source)
    if isinstance(value, Mapping):
        try:
            return LiveAnchor(
                anchor_id=anchor_id,
                x=int(value["x"]),
                y=int(value["y"]),
                width=int(value["width"]),
                height=int(value["height"]),
                source=str(value.get("source", source)),
                metadata=dict(value.get("metadata", {})),  # type: ignore[arg-type]
            )
        except KeyError as exc:
            raise DynamicRegionResolverError(f"Live parent {anchor_id!r} is missing {exc.args[0]!r}.") from exc
    raise DynamicRegionResolverError(f"Unsupported live parent type: {type(value).__name__}.")


def parse_live_parent_spec(value: str) -> tuple[str, LiveAnchor]:
    if not isinstance(value, str) or ":" not in value:
        raise DynamicRegionResolverError("Live parent must use REGION_ID:x,y,width,height format.")
    region_id, raw_bounds = value.split(":", 1)
    clean_region_id = _required_text(region_id, "region_id")
    parts = [part.strip() for part in raw_bounds.split(",")]
    if len(parts) != 4:
        raise DynamicRegionResolverError("Live parent bounds must include x,y,width,height.")
    try:
        x, y, width, height = (int(part) for part in parts)
    except ValueError as exc:
        raise DynamicRegionResolverError("Live parent bounds must be integers.") from exc
    return clean_region_id, LiveAnchor(
        anchor_id=clean_region_id,
        x=x,
        y=y,
        width=width,
        height=height,
        source="manual",
    )


def parent_region_for_child(region_id: str) -> str:
    clean_region_id = _required_text(region_id, "region_id")
    if clean_region_id.startswith("B"):
        return "B01"
    if clean_region_id.startswith("S"):
        return "S01"
    if clean_region_id.startswith("R"):
        return "R01"
    raise DynamicRegionResolverError(f"Could not infer parent region for {clean_region_id!r}.")


def write_resolution_overlay_svg(
    reports: Sequence[DynamicRegionResolutionReport],
    output_dir: Path | str = Path("exports/diagnostics"),
) -> Path:
    if not reports:
        raise DynamicRegionResolverError("At least one dynamic region report is required for overlay output.")
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    filename = "dynamic_region_overlay_" + "_".join(report.parent_region_id for report in reports) + ".svg"
    svg_path = output_path / filename
    max_right = max(
        [report.live_parent.right for report in reports]
        + [result.resolved_region.right for report in reports for result in report.results]
    )
    max_bottom = max(
        [report.live_parent.bottom for report in reports]
        + [result.resolved_region.bottom for report in reports for result in report.results]
    )
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{max_right + 20}" height="{max_bottom + 20}" viewBox="0 0 {max_right + 20} {max_bottom + 20}">',
        '<rect width="100%" height="100%" fill="#111827"/>',
    ]
    for report in reports:
        parent = report.live_parent
        lines.append(
            f'<rect x="{parent.x}" y="{parent.y}" width="{parent.width}" height="{parent.height}" '
            'fill="none" stroke="#38bdf8" stroke-width="3"/>'
        )
        lines.append(
            f'<text x="{parent.x + 6}" y="{parent.y + 18}" fill="#e0f2fe" font-family="Arial" font-size="14">'
            f"{parent.anchor_id} live parent</text>"
        )
        for result in report.results:
            region = result.resolved_region
            lines.append(
                f'<rect x="{region.x}" y="{region.y}" width="{region.width}" height="{region.height}" '
                'fill="rgba(34,197,94,0.18)" stroke="#22c55e" stroke-width="2"/>'
            )
            lines.append(
                f'<text x="{region.x + 4}" y="{region.y + 14}" fill="#dcfce7" font-family="Arial" font-size="12">'
                f"{region.region_id}</text>"
            )
    lines.append("</svg>")
    svg_path.write_text("\n".join(lines), encoding="utf-8")
    return svg_path


def _contains_region(parent: SafeRegion, child: SafeRegion) -> bool:
    return parent.x <= child.x and parent.y <= child.y and child.right <= parent.right and child.bottom <= parent.bottom


def _clamp_inside_parent(
    x: int,
    y: int,
    width: int,
    height: int,
    parent: LiveAnchor,
) -> tuple[int, int, int, int, bool]:
    original = (x, y, width, height)
    if width > parent.width:
        width = parent.width
        x = parent.x
    else:
        x = min(max(x, parent.x), parent.right - width)
    if height > parent.height:
        height = parent.height
        y = parent.y
    else:
        y = min(max(y, parent.y), parent.bottom - height)
    return x, y, width, height, (x, y, width, height) != original


def _validate_bounds(x: int, y: int, width: int, height: int, *, label: str) -> None:
    values = (x, y, width, height)
    if not all(isinstance(value, int) and not isinstance(value, bool) for value in values):
        raise DynamicRegionResolverError(f"{label} bounds must be integers.")
    if x < 0 or y < 0:
        raise DynamicRegionResolverError(f"{label} x and y must be non-negative.")
    if width < 1 or height < 1:
        raise DynamicRegionResolverError(f"{label} width and height must be greater than zero.")


def _required_text(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DynamicRegionResolverError(f"{field_name} must be a non-empty string.")
    return value.strip()
