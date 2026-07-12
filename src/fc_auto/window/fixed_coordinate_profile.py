from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from fc_auto.window.game_window import GameWindowCandidate, GameWindowError
from fc_auto.window.dpi_awareness import normalize_coordinate_mode


@dataclass(frozen=True, slots=True)
class WindowNormalizationProfile:
    profile_id: str = "fc_online_1280x720_fixed"
    coordinate_space: str = "game_client"
    desired_client_width: int = 1280
    desired_client_height: int = 720
    desired_window_left: int = 0
    desired_window_top: int = 0
    tolerance_px: int = 5

    def __post_init__(self) -> None:
        if not isinstance(self.profile_id, str) or not self.profile_id.strip():
            raise GameWindowError("Profile id must be a non-empty string.")
        if self.coordinate_space != "game_client":
            raise GameWindowError("Window normalization coordinate_space must be game_client.")
        _require_positive_int(self.desired_client_width, "desired_client_width")
        _require_positive_int(self.desired_client_height, "desired_client_height")
        _require_int(self.desired_window_left, "desired_window_left")
        _require_int(self.desired_window_top, "desired_window_top")
        if not isinstance(self.tolerance_px, int) or isinstance(self.tolerance_px, bool) or self.tolerance_px < 0:
            raise GameWindowError("tolerance_px must be a non-negative integer.")
        object.__setattr__(self, "profile_id", self.profile_id.strip())

    @classmethod
    def fc_online_1280x720_fixed(cls) -> "WindowNormalizationProfile":
        return cls()

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "coordinate_space": self.coordinate_space,
            "desired_client_size": {
                "width": self.desired_client_width,
                "height": self.desired_client_height,
            },
            "desired_window_position": {
                "left": self.desired_window_left,
                "top": self.desired_window_top,
            },
            "tolerance_px": self.tolerance_px,
        }


@dataclass(frozen=True, slots=True)
class FixedCoordinateTransformer:
    client_origin_x: int
    client_origin_y: int

    def __post_init__(self) -> None:
        _require_int(self.client_origin_x, "client_origin_x")
        _require_int(self.client_origin_y, "client_origin_y")

    @classmethod
    def from_candidate(cls, candidate: GameWindowCandidate) -> "FixedCoordinateTransformer":
        return cls(
            client_origin_x=candidate.client_bounds.origin_x,
            client_origin_y=candidate.client_bounds.origin_y,
        )

    def point_to_screen(self, x: int, y: int) -> dict[str, int]:
        _require_int(x, "x")
        _require_int(y, "y")
        return {"x": self.client_origin_x + x, "y": self.client_origin_y + y}

    def region_to_screen(self, x: int, y: int, width: int, height: int) -> dict[str, int]:
        _require_int(x, "x")
        _require_int(y, "y")
        _require_positive_int(width, "width")
        _require_positive_int(height, "height")
        return {
            "x": self.client_origin_x + x,
            "y": self.client_origin_y + y,
            "width": width,
            "height": height,
        }

    def to_dict(self) -> dict[str, dict[str, int] | str]:
        return {
            "coordinate_space": "game_client",
            "client_origin": {"x": self.client_origin_x, "y": self.client_origin_y},
        }


def _require_int(value: object, field_name: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise GameWindowError(f"{field_name} must be an integer.")


def _require_positive_int(value: object, field_name: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise GameWindowError(f"{field_name} must be a positive integer.")


@dataclass(frozen=True, slots=True)
class FixedCoordinateRegion:
    target_id: str
    x: int
    y: int
    width: int
    height: int
    legacy_id: str | None = None
    expected_text: str | None = None
    enabled: bool = True
    status: str = "ready"
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _require_text(self.target_id, "target_id"))
        _require_non_negative_int(self.x, "x")
        _require_non_negative_int(self.y, "y")
        _require_positive_int(self.width, "width")
        _require_positive_int(self.height, "height")
        if self.legacy_id is not None:
            object.__setattr__(self, "legacy_id", _require_text(self.legacy_id, "legacy_id"))
        if self.expected_text is not None:
            object.__setattr__(self, "expected_text", _require_text(self.expected_text, "expected_text"))
        _require_bool(self.enabled, "enabled")
        object.__setattr__(self, "status", _validation_status(self.status))
        object.__setattr__(self, "metadata", deepcopy(self.metadata or {}))

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "legacy_id": self.legacy_id,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "expected_text": self.expected_text,
            "enabled": self.enabled,
            "status": self.status,
            "metadata": deepcopy(self.metadata or {}),
        }


@dataclass(frozen=True, slots=True)
class FixedClickTarget:
    target_id: str
    center_x: int
    center_y: int
    legacy_id: str | None = None
    bbox_x: int | None = None
    bbox_y: int | None = None
    bbox_width: int | None = None
    bbox_height: int | None = None
    enabled: bool = True
    status: str = "ready"
    note: str | None = None
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _require_text(self.target_id, "target_id"))
        _require_non_negative_int(self.center_x, "center_x")
        _require_non_negative_int(self.center_y, "center_y")
        if self.legacy_id is not None:
            object.__setattr__(self, "legacy_id", _require_text(self.legacy_id, "legacy_id"))
        bbox_values = (self.bbox_x, self.bbox_y, self.bbox_width, self.bbox_height)
        if any(value is not None for value in bbox_values):
            if any(value is None for value in bbox_values):
                raise GameWindowError("Click target bounding box requires x, y, width, and height.")
            _require_non_negative_int(self.bbox_x, "bbox_x")
            _require_non_negative_int(self.bbox_y, "bbox_y")
            _require_positive_int(self.bbox_width, "bbox_width")
            _require_positive_int(self.bbox_height, "bbox_height")
        _require_bool(self.enabled, "enabled")
        object.__setattr__(self, "status", _validation_status(self.status))
        if self.note is not None:
            object.__setattr__(self, "note", _require_text(self.note, "note"))
        object.__setattr__(self, "metadata", deepcopy(self.metadata or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "legacy_id": self.legacy_id,
            "center_x": self.center_x,
            "center_y": self.center_y,
            "bbox": self.bbox,
            "enabled": self.enabled,
            "status": self.status,
            "note": self.note,
            "metadata": deepcopy(self.metadata or {}),
        }

    @property
    def bbox(self) -> dict[str, int] | None:
        if self.bbox_x is None:
            return None
        return {
            "x": self.bbox_x,
            "y": self.bbox_y,
            "width": self.bbox_width or 0,
            "height": self.bbox_height or 0,
        }


@dataclass(frozen=True, slots=True)
class FixedProfileValidationFinding:
    category: str
    target_id: str
    status: str
    valid: bool
    message: str
    warnings: tuple[str, ...] = ()
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "category", _require_text(self.category, "category"))
        object.__setattr__(self, "target_id", _require_text(self.target_id, "target_id"))
        object.__setattr__(self, "status", _validation_status(self.status))
        _require_bool(self.valid, "valid")
        object.__setattr__(self, "message", _require_text(self.message, "message"))
        object.__setattr__(self, "warnings", tuple(str(item) for item in self.warnings))
        object.__setattr__(self, "metadata", deepcopy(self.metadata or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "target_id": self.target_id,
            "status": self.status,
            "valid": self.valid,
            "message": self.message,
            "warnings": list(self.warnings),
            "metadata": deepcopy(self.metadata or {}),
        }


@dataclass(frozen=True, slots=True)
class FixedProfileValidationReport:
    profile_id: str
    ready: bool
    ocr_regions_ready: bool
    findings: tuple[FixedProfileValidationFinding, ...]
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "profile_id", _require_text(self.profile_id, "profile_id"))
        _require_bool(self.ready, "ready")
        _require_bool(self.ocr_regions_ready, "ocr_regions_ready")
        object.__setattr__(self, "findings", tuple(self.findings))
        object.__setattr__(self, "metadata", deepcopy(self.metadata or {}))

    @property
    def status_counts(self) -> dict[str, int]:
        counts = {"ready": 0, "review_needed": 0, "not_ready": 0}
        for finding in self.findings:
            counts[finding.status] += 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "ready": self.ready,
            "ocr_regions_ready": self.ocr_regions_ready,
            "status_counts": self.status_counts,
            "findings": [finding.to_dict() for finding in self.findings],
            "metadata": deepcopy(self.metadata or {}),
        }


@dataclass(frozen=True, slots=True)
class ResolvedFixedRegion:
    target_id: str
    reference_region: FixedCoordinateRegion
    live_client_region: dict[str, int]
    screen_region: dict[str, int]
    scale_x: float
    scale_y: float
    client_origin: dict[str, int]
    valid: bool = True
    warnings: tuple[str, ...] = ()
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _require_text(self.target_id, "target_id"))
        if not isinstance(self.reference_region, FixedCoordinateRegion):
            raise GameWindowError("Resolved fixed region requires a FixedCoordinateRegion reference.")
        _validate_bounds_dict(self.live_client_region, "live_client_region")
        _validate_bounds_dict(self.screen_region, "screen_region")
        if self.scale_x <= 0 or self.scale_y <= 0:
            raise GameWindowError("Resolved fixed region scale values must be positive.")
        _validate_point_dict(self.client_origin, "client_origin")
        _require_bool(self.valid, "valid")
        object.__setattr__(self, "warnings", tuple(str(item) for item in self.warnings))
        object.__setattr__(self, "live_client_region", deepcopy(self.live_client_region))
        object.__setattr__(self, "screen_region", deepcopy(self.screen_region))
        object.__setattr__(self, "client_origin", deepcopy(self.client_origin))
        object.__setattr__(self, "metadata", deepcopy(self.metadata or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "reference_region": self.reference_region.to_dict(),
            "live_client_region": deepcopy(self.live_client_region),
            "screen_region": deepcopy(self.screen_region),
            "scale_x": self.scale_x,
            "scale_y": self.scale_y,
            "client_origin": deepcopy(self.client_origin),
            "valid": self.valid,
            "warnings": list(self.warnings),
            "metadata": deepcopy(self.metadata or {}),
        }


@dataclass(frozen=True, slots=True)
class FixedCoordinateProfile:
    profile_id: str
    coordinate_space: str
    reference_client_width: int
    reference_client_height: int
    regions: dict[str, FixedCoordinateRegion]
    click_targets: dict[str, FixedClickTarget]
    table_contracts: dict[str, dict[str, Any]]
    preprocess_hints: dict[str, str]
    expected_text_hints: dict[str, Any]
    notes: tuple[str, ...] = ()
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "profile_id", _require_text(self.profile_id, "profile_id"))
        if self.coordinate_space not in {
            "game_client",
            "game_client_logical_pixels",
            "game_client_physical_pixels",
        }:
            raise GameWindowError(
                "Fixed coordinate profile coordinate_space must be game_client, "
                "game_client_logical_pixels, or game_client_physical_pixels."
            )
        _require_positive_int(self.reference_client_width, "reference_client_width")
        _require_positive_int(self.reference_client_height, "reference_client_height")
        if not self.regions:
            raise GameWindowError("Fixed coordinate profile requires at least one region.")
        object.__setattr__(self, "regions", dict(self.regions))
        object.__setattr__(self, "click_targets", dict(self.click_targets))
        object.__setattr__(self, "table_contracts", deepcopy(self.table_contracts))
        object.__setattr__(self, "preprocess_hints", dict(self.preprocess_hints))
        object.__setattr__(self, "expected_text_hints", deepcopy(self.expected_text_hints))
        object.__setattr__(self, "notes", tuple(str(note) for note in self.notes))
        object.__setattr__(self, "metadata", deepcopy(self.metadata or {}))
        self.validate_reference_bounds()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FixedCoordinateProfile":
        try:
            profile_id = data["profile_id"]
            regions = data["regions"]
        except KeyError as exc:
            raise GameWindowError(f"Fixed coordinate profile is missing required field: {exc.args[0]}.") from exc
        client_width, client_height = _client_size_from_profile_data(data)

        parsed_regions = {
            target_id: FixedCoordinateRegion(
                target_id=target_id,
                x=int(region["x"]),
                y=int(region["y"]),
                width=int(region["width"]),
                height=int(region["height"]),
                legacy_id=region.get("legacy_id"),
                expected_text=region.get("expected_text"),
                enabled=bool(region.get("enabled", True)),
                status=str(region.get("status", "ready")),
                metadata={key: deepcopy(value) for key, value in region.items() if key not in _REGION_FIELDS},
            )
            for target_id, region in regions.items()
        }
        click_targets = {
            target_id: FixedClickTarget(
                target_id=target_id,
                center_x=int(target.get("center_x", target.get("click_x"))),
                center_y=int(target.get("center_y", target.get("click_y"))),
                legacy_id=target.get("legacy_id"),
                bbox_x=_optional_int(target.get("bbox_x")),
                bbox_y=_optional_int(target.get("bbox_y")),
                bbox_width=_optional_int(target.get("bbox_width")),
                bbox_height=_optional_int(target.get("bbox_height")),
                enabled=bool(target.get("enabled", True)),
                status=str(target.get("status", "ready")),
                note=target.get("note"),
                metadata={key: deepcopy(value) for key, value in target.items() if key not in _CLICK_FIELDS},
            )
            for target_id, target in data.get("click_targets", {}).items()
        }
        return cls(
            profile_id=str(profile_id),
            coordinate_space=str(data.get("coordinate_space", "game_client")),
            reference_client_width=client_width,
            reference_client_height=client_height,
            regions=parsed_regions,
            click_targets=click_targets,
            table_contracts=deepcopy(data.get("table_contracts", {})),
            preprocess_hints={str(key): str(value) for key, value in data.get("preprocess_hints", {}).items()},
            expected_text_hints=deepcopy(data.get("expected_text_hints", {})),
            notes=tuple(str(note) for note in data.get("notes", ())),
            metadata=deepcopy(data.get("metadata", {})),
        )

    @classmethod
    def load_from_path(cls, path: Path | str) -> "FixedCoordinateProfile":
        profile_path = Path(path)
        if not profile_path.exists():
            raise GameWindowError(f"Fixed coordinate profile does not exist: {profile_path}.")
        try:
            data = json.loads(profile_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise GameWindowError(f"Could not load fixed coordinate profile: {exc}") from exc
        return cls.from_dict(data)

    def get_region(self, target_id: str) -> FixedCoordinateRegion:
        clean_target = _require_text(target_id, "target_id")
        try:
            return self.regions[clean_target]
        except KeyError as exc:
            raise GameWindowError(f"Unknown fixed-coordinate target {clean_target!r}.") from exc

    @property
    def coordinate_mode(self) -> str:
        if self.coordinate_space == "game_client_physical_pixels":
            return "physical"
        return "logical"

    def validate_coordinate_mode(self, coordinate_mode: str) -> str:
        mode = normalize_coordinate_mode(coordinate_mode)
        if self.coordinate_space == "game_client_physical_pixels" and mode != "physical":
            raise GameWindowError("Physical fixed profile requires coordinate_mode physical.")
        if self.coordinate_space == "game_client_logical_pixels" and mode != "logical":
            raise GameWindowError("Logical fixed profile requires coordinate_mode logical.")
        return mode

    def validate_reference_bounds(self) -> None:
        for region in self.regions.values():
            if not region.enabled:
                continue
            if region.right > self.reference_client_width or region.bottom > self.reference_client_height:
                raise GameWindowError(
                    f"Fixed-coordinate region {region.target_id!r} exceeds reference client bounds."
                )
        for target in self.click_targets.values():
            if not target.enabled:
                continue
            if target.center_x >= self.reference_client_width or target.center_y >= self.reference_client_height:
                raise GameWindowError(
                    f"Fixed-coordinate click target {target.target_id!r} exceeds reference client bounds."
                )

    def validate_profile(self) -> FixedProfileValidationReport:
        findings: list[FixedProfileValidationFinding] = []
        for region in self.regions.values():
            in_bounds = (
                region.x < self.reference_client_width
                and region.y < self.reference_client_height
                and region.right <= self.reference_client_width
                and region.bottom <= self.reference_client_height
            )
            valid = region.enabled and in_bounds
            status = "ready" if valid and region.status == "ready" else region.status
            if not valid:
                status = "not_ready"
            findings.append(FixedProfileValidationFinding(
                category="ocr_region",
                target_id=region.target_id,
                status=status,
                valid=valid,
                message=(
                    "OCR region is enabled and inside the fixed client bounds."
                    if valid else "OCR region is disabled or outside the fixed client bounds and must not be used."
                ),
                metadata={"bounds": {"x": region.x, "y": region.y, "width": region.width, "height": region.height}},
            ))
        for target in self.click_targets.values():
            findings.append(self._validate_click_target(target))
        for target_id, contract in self.table_contracts.items():
            findings.append(self._validate_table_contract(target_id, contract))
        ocr_ready = all(item.valid for item in findings if item.category == "ocr_region")
        ready = all(item.status == "ready" for item in findings)
        return FixedProfileValidationReport(
            profile_id=self.profile_id,
            ready=ready,
            ocr_regions_ready=ocr_ready,
            findings=tuple(findings),
            metadata={
                "coordinate_space": self.coordinate_space,
                "client_size": {"width": self.reference_client_width, "height": self.reference_client_height},
                "coordinate_scaling": "none",
                "click_targets_executed": False,
            },
        )

    def _validate_click_target(self, target: FixedClickTarget) -> FixedProfileValidationFinding:
        warnings: list[str] = []
        point_in_bounds = 0 <= target.center_x < self.reference_client_width and 0 <= target.center_y < self.reference_client_height
        bbox_in_bounds = True
        point_in_bbox = True
        if target.bbox is not None:
            bbox = target.bbox
            bbox_in_bounds = (
                bbox["x"] < self.reference_client_width
                and bbox["y"] < self.reference_client_height
                and bbox["x"] + bbox["width"] <= self.reference_client_width
                and bbox["y"] + bbox["height"] <= self.reference_client_height
            )
            point_in_bbox = (
                bbox["x"] <= target.center_x < bbox["x"] + bbox["width"]
                and bbox["y"] <= target.center_y < bbox["y"] + bbox["height"]
            )
            if not point_in_bbox:
                warnings.append("Click point is outside its declared bounding box.")
        valid = target.enabled and point_in_bounds and bbox_in_bounds
        if not point_in_bounds:
            warnings.append("Click point is outside the 1920x1080 game-client bounds.")
        if not bbox_in_bounds:
            warnings.append("Click target bounding box is outside the game-client bounds.")
        if not valid:
            status = "not_ready"
            message = "Click target is disabled or invalid and must not be used."
        elif target.status == "review_needed" or not point_in_bbox:
            status = "review_needed"
            message = "Click target is stored but requires manual review before future use."
        else:
            status = "ready"
            message = "Click target coordinates are inside the fixed client bounds."
        return FixedProfileValidationFinding(
            category="click_target",
            target_id=target.target_id,
            status=status,
            valid=valid,
            message=message,
            warnings=tuple(warnings),
            metadata={"enabled": target.enabled, "point": {"x": target.center_x, "y": target.center_y}, "bbox": target.bbox},
        )

    def _validate_table_contract(self, target_id: str, contract: dict[str, Any]) -> FixedProfileValidationFinding:
        if "table_target" not in contract:
            return FixedProfileValidationFinding(
                category="table_contract",
                target_id=target_id,
                status="ready",
                valid=True,
                message="Non-order table layout metadata is available for diagnostics.",
                metadata={"row_scanning_enabled": bool(contract.get("row_scanning_enabled", False))},
            )
        required = ("header_height", "data_start_y", "row_height", "visible_row_count")
        missing = tuple(field for field in required if contract.get(field) is None)
        enabled = bool(contract.get("row_scanning_enabled", True))
        direct_target = contract.get("direct_diagnostic_target")
        if not enabled and isinstance(direct_target, str) and direct_target in self.regions:
            return FixedProfileValidationFinding(
                category="table_contract",
                target_id=target_id,
                status="ready",
                valid=True,
                message="Dynamic table scanning is disabled; the calibrated direct-row region is ready.",
                metadata={
                    "row_scanning_enabled": False,
                    "missing_values": list(missing),
                    "direct_diagnostic_target": direct_target,
                    "validation_level": "info",
                },
            )
        if missing or not enabled:
            return FixedProfileValidationFinding(
                category="table_contract",
                target_id=target_id,
                status="review_needed",
                valid=False,
                message="Table row scanning is disabled until the incomplete contract is calibrated.",
                warnings=tuple(f"Missing table contract value: {field}." for field in missing),
                metadata={"row_scanning_enabled": enabled, "missing_values": list(missing)},
            )
        return FixedProfileValidationFinding(
            category="table_contract",
            target_id=target_id,
            status="ready",
            valid=True,
            message="Table contract is complete for diagnostic row scanning.",
            metadata={"row_scanning_enabled": enabled, "missing_values": []},
        )

    def validate_fixed_client_profile(self, *, expected_width: int = 1920, expected_height: int = 1080) -> None:
        _require_positive_int(expected_width, "expected_width")
        _require_positive_int(expected_height, "expected_height")
        if self.reference_client_width != expected_width or self.reference_client_height != expected_height:
            raise GameWindowError(
                "Fixed coordinate profile must use the approved client size "
                f"{expected_width}x{expected_height}; got "
                f"{self.reference_client_width}x{self.reference_client_height}."
            )

    def resolve_region(
        self,
        target_id: str,
        *,
        live_client_width: int,
        live_client_height: int,
        client_origin_x: int,
        client_origin_y: int,
        tolerance_px: int = 0,
        coordinate_mode: str | None = None,
    ) -> ResolvedFixedRegion:
        region = self.get_region(target_id)
        mode = self.validate_coordinate_mode(coordinate_mode or self.coordinate_mode)
        finding = next(item for item in self.validate_profile().findings if item.category == "ocr_region" and item.target_id == target_id)
        if not finding.valid:
            raise GameWindowError(f"Fixed-coordinate target {target_id!r} is not valid for use: {finding.message}")
        self.validate_live_client_size(live_client_width, live_client_height, tolerance_px=tolerance_px)
        live_region = {
            "x": region.x,
            "y": region.y,
            "width": region.width,
            "height": region.height,
        }
        transformer = FixedCoordinateTransformer(client_origin_x=client_origin_x, client_origin_y=client_origin_y)
        return ResolvedFixedRegion(
            target_id=region.target_id,
            reference_region=region,
            live_client_region=live_region,
            screen_region=transformer.region_to_screen(
                live_region["x"],
                live_region["y"],
                live_region["width"],
                live_region["height"],
            ),
            scale_x=1.0,
            scale_y=1.0,
            client_origin={"x": client_origin_x, "y": client_origin_y},
            valid=finding.valid,
            warnings=finding.warnings,
            metadata={
                "fixed_client_size": {
                    "width": self.reference_client_width,
                    "height": self.reference_client_height,
                },
                "live_client_size": {"width": live_client_width, "height": live_client_height},
                "coordinate_scaling": "none",
                "coordinate_mode": mode,
                "coordinate_space": self.coordinate_space,
                "tolerance_px": tolerance_px,
            },
        )

    def validate_live_client_size(
        self,
        live_client_width: int,
        live_client_height: int,
        *,
        tolerance_px: int = 0,
    ) -> None:
        _require_positive_int(live_client_width, "live_client_width")
        _require_positive_int(live_client_height, "live_client_height")
        if not isinstance(tolerance_px, int) or isinstance(tolerance_px, bool) or tolerance_px < 0:
            raise GameWindowError("tolerance_px must be a non-negative integer.")
        width_delta = abs(live_client_width - self.reference_client_width)
        height_delta = abs(live_client_height - self.reference_client_height)
        if width_delta > tolerance_px or height_delta > tolerance_px:
            raise GameWindowError(
                "Live client size does not match the fixed coordinate profile "
                f"(width_delta={width_delta}, height_delta={height_delta}, tolerance={tolerance_px})."
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "coordinate_space": self.coordinate_space,
            "client_width": self.reference_client_width,
            "client_height": self.reference_client_height,
            "reference_client": {
                "width": self.reference_client_width,
                "height": self.reference_client_height,
            },
            "regions": {target: region.to_dict() for target, region in self.regions.items()},
            "click_targets": {target: click.to_dict() for target, click in self.click_targets.items()},
            "table_contracts": deepcopy(self.table_contracts),
            "preprocess_hints": dict(self.preprocess_hints),
            "expected_text_hints": deepcopy(self.expected_text_hints),
            "notes": self.notes,
            "metadata": deepcopy(self.metadata or {}),
        }


def _require_text(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise GameWindowError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _require_non_negative_int(value: object, field_name: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise GameWindowError(f"{field_name} must be a non-negative integer.")


def _require_bool(value: object, field_name: str) -> None:
    if not isinstance(value, bool):
        raise GameWindowError(f"{field_name} must be a boolean.")


def _validation_status(value: object) -> str:
    status = _require_text(value, "status").lower()
    if status not in {"ready", "review_needed", "not_ready"}:
        raise GameWindowError("status must be ready, review_needed, or not_ready.")
    return status


def _optional_int(value: object) -> int | None:
    return None if value is None else int(value)


def _validate_bounds_dict(value: dict[str, int], field_name: str) -> None:
    for key in ("x", "y", "width", "height"):
        if key not in value:
            raise GameWindowError(f"{field_name} is missing {key}.")
    _require_non_negative_int(value["x"], f"{field_name}.x")
    _require_non_negative_int(value["y"], f"{field_name}.y")
    _require_positive_int(value["width"], f"{field_name}.width")
    _require_positive_int(value["height"], f"{field_name}.height")


def _validate_point_dict(value: dict[str, int], field_name: str) -> None:
    for key in ("x", "y"):
        if key not in value:
            raise GameWindowError(f"{field_name} is missing {key}.")
        _require_int(value[key], f"{field_name}.{key}")


_REGION_FIELDS = {"legacy_id", "x", "y", "width", "height", "expected_text", "enabled", "status"}
_CLICK_FIELDS = {
    "legacy_id", "center_x", "center_y", "click_x", "click_y", "bbox_x", "bbox_y", "bbox_width",
    "bbox_height", "enabled", "status", "note",
}


def _client_size_from_profile_data(data: dict[str, Any]) -> tuple[int, int]:
    if "client_width" in data or "client_height" in data:
        try:
            width = int(data["client_width"])
            height = int(data["client_height"])
        except KeyError as exc:
            raise GameWindowError(f"Fixed coordinate profile is missing required field: {exc.args[0]}.") from exc
        return (width, height)
    try:
        reference_client = data["reference_client"]
        return (int(reference_client["width"]), int(reference_client["height"]))
    except KeyError as exc:
        raise GameWindowError(f"Fixed coordinate profile is missing required field: {exc.args[0]}.") from exc
