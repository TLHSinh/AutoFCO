from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import json

from fc_auto.window.game_window import GameWindowCandidate, GameWindowSearchQuery
from fc_auto.window.game_window_finder import GameWindowFinder
from fc_auto.window.window_provider import WindowProvider


class FixedProfileRegistryError(ValueError):
    """Raised when fixed-profile registry data is invalid or cannot be matched."""


@dataclass(frozen=True, slots=True)
class FixedProfileRegistryEntry:
    profile_id: str
    environment_name: str
    logical_client_width: int
    logical_client_height: int
    physical_client_width: int
    physical_client_height: int
    windows_scale_percent: int
    fixed_profile: Path
    digit_template_dir: Path
    status: str
    coordinate_mode: str
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FixedProfileRegistryEntry":
        required = (
            "profile_id",
            "environment_name",
            "logical_client_width",
            "logical_client_height",
            "physical_client_width",
            "physical_client_height",
            "windows_scale_percent",
            "fixed_profile",
            "digit_template_dir",
            "status",
            "coordinate_mode",
        )
        missing = [key for key in required if key not in data]
        if missing:
            raise FixedProfileRegistryError(f"Profile registry entry is missing: {', '.join(missing)}.")
        metadata = {key: value for key, value in data.items() if key not in required}
        entry = cls(
            profile_id=_require_text(data["profile_id"], "profile_id"),
            environment_name=_require_text(data["environment_name"], "environment_name"),
            logical_client_width=_positive_int(data["logical_client_width"], "logical_client_width"),
            logical_client_height=_positive_int(data["logical_client_height"], "logical_client_height"),
            physical_client_width=_positive_int(data["physical_client_width"], "physical_client_width"),
            physical_client_height=_positive_int(data["physical_client_height"], "physical_client_height"),
            windows_scale_percent=_positive_int(data["windows_scale_percent"], "windows_scale_percent"),
            fixed_profile=Path(_require_text(data["fixed_profile"], "fixed_profile")),
            digit_template_dir=Path(_require_text(data["digit_template_dir"], "digit_template_dir")),
            status=_require_text(data["status"], "status").lower(),
            coordinate_mode=_require_text(data["coordinate_mode"], "coordinate_mode").lower(),
            metadata=metadata,
        )
        if entry.status not in {"validated", "unvalidated"}:
            raise FixedProfileRegistryError("Profile registry status must be validated or unvalidated.")
        if entry.coordinate_mode != "physical":
            raise FixedProfileRegistryError("Only physical fixed profiles are supported by the registry.")
        _parse_digit_template_min_confidence(entry.metadata.get("digit_template_min_confidence"))
        return entry

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "profile_id": self.profile_id,
            "environment_name": self.environment_name,
            "logical_client_width": self.logical_client_width,
            "logical_client_height": self.logical_client_height,
            "physical_client_width": self.physical_client_width,
            "physical_client_height": self.physical_client_height,
            "windows_scale_percent": self.windows_scale_percent,
            "fixed_profile": str(self.fixed_profile),
            "digit_template_dir": str(self.digit_template_dir),
            "status": self.status,
            "coordinate_mode": self.coordinate_mode,
        }
        payload.update(self.metadata)
        return payload


@dataclass(frozen=True, slots=True)
class SelectedProfileContext:
    profile_id: str
    fixed_profile_path: Path
    digit_template_dir: Path
    physical_client_width: int
    physical_client_height: int
    status: str
    coordinate_mode: str
    selected_from_registry: bool
    allow_unvalidated_profile_diagnostic: bool = False
    digit_template_min_confidence: dict[str, float] = field(default_factory=dict)

    @classmethod
    def from_registry_entry(
        cls,
        entry: FixedProfileRegistryEntry,
        *,
        fixed_profile_path: Path | None = None,
        digit_template_dir: Path | None = None,
        allow_unvalidated_profile_diagnostic: bool = False,
    ) -> "SelectedProfileContext":
        return cls(
            profile_id=entry.profile_id,
            fixed_profile_path=fixed_profile_path or entry.fixed_profile,
            digit_template_dir=digit_template_dir or entry.digit_template_dir,
            physical_client_width=entry.physical_client_width,
            physical_client_height=entry.physical_client_height,
            status=entry.status,
            coordinate_mode=entry.coordinate_mode,
            selected_from_registry=True,
            allow_unvalidated_profile_diagnostic=allow_unvalidated_profile_diagnostic,
            digit_template_min_confidence=_parse_digit_template_min_confidence(
                entry.metadata.get("digit_template_min_confidence")
            ),
        )

    @classmethod
    def diagnostic_from_profile(
        cls,
        *,
        profile_id: str,
        fixed_profile_path: Path,
        digit_template_dir: Path,
        physical_client_width: int,
        physical_client_height: int,
        status: str,
        coordinate_mode: str,
        allow_unvalidated_profile_diagnostic: bool,
        digit_template_min_confidence: dict[str, float] | None = None,
    ) -> "SelectedProfileContext":
        return cls(
            profile_id=_require_text(profile_id, "profile_id"),
            fixed_profile_path=fixed_profile_path,
            digit_template_dir=digit_template_dir,
            physical_client_width=_positive_int(physical_client_width, "physical_client_width"),
            physical_client_height=_positive_int(physical_client_height, "physical_client_height"),
            status=_require_text(status, "status").lower(),
            coordinate_mode=_require_text(coordinate_mode, "coordinate_mode").lower(),
            selected_from_registry=False,
            allow_unvalidated_profile_diagnostic=allow_unvalidated_profile_diagnostic,
            digit_template_min_confidence=_parse_digit_template_min_confidence(digit_template_min_confidence),
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SelectedProfileContext":
        return cls(
            profile_id=_require_text(data["profile_id"], "profile_id"),
            fixed_profile_path=Path(_require_text(data["fixed_profile_path"], "fixed_profile_path")),
            digit_template_dir=Path(_require_text(data["digit_template_dir"], "digit_template_dir")),
            physical_client_width=_positive_int(data["physical_client_width"], "physical_client_width"),
            physical_client_height=_positive_int(data["physical_client_height"], "physical_client_height"),
            status=_require_text(data["status"], "status").lower(),
            coordinate_mode=_require_text(data["coordinate_mode"], "coordinate_mode").lower(),
            selected_from_registry=bool(data.get("selected_from_registry", False)),
            allow_unvalidated_profile_diagnostic=bool(data.get("allow_unvalidated_profile_diagnostic", False)),
            digit_template_min_confidence=_parse_digit_template_min_confidence(
                data.get("digit_template_min_confidence")
            ),
        )

    def __post_init__(self) -> None:
        _positive_int(self.physical_client_width, "physical_client_width")
        _positive_int(self.physical_client_height, "physical_client_height")
        if self.status not in {"validated", "unvalidated"}:
            raise FixedProfileRegistryError("Selected profile status must be validated or unvalidated.")
        if self.coordinate_mode != "physical":
            raise FixedProfileRegistryError("Selected live BUY profile context must use physical coordinate mode.")
        if not isinstance(self.selected_from_registry, bool):
            raise FixedProfileRegistryError("selected_from_registry must be a boolean.")
        if not isinstance(self.allow_unvalidated_profile_diagnostic, bool):
            raise FixedProfileRegistryError("allow_unvalidated_profile_diagnostic must be a boolean.")
        object.__setattr__(
            self,
            "digit_template_min_confidence",
            _parse_digit_template_min_confidence(self.digit_template_min_confidence),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "fixed_profile_path": str(self.fixed_profile_path),
            "digit_template_dir": str(self.digit_template_dir),
            "physical_client_width": self.physical_client_width,
            "physical_client_height": self.physical_client_height,
            "status": self.status,
            "coordinate_mode": self.coordinate_mode,
            "selected_from_registry": self.selected_from_registry,
            "allow_unvalidated_profile_diagnostic": self.allow_unvalidated_profile_diagnostic,
            "digit_template_min_confidence": dict(self.digit_template_min_confidence),
        }

    def digit_template_confidence_for(self, target_id: str) -> float | None:
        return self.digit_template_min_confidence.get(_require_text(target_id, "target_id"))


@dataclass(frozen=True, slots=True)
class FixedProfileRegistry:
    version: int
    profiles: tuple[FixedProfileRegistryEntry, ...]
    path: Path | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, path: Path | None = None) -> "FixedProfileRegistry":
        version = _positive_int(data.get("version"), "version")
        raw_profiles = data.get("profiles")
        if not isinstance(raw_profiles, list) or not raw_profiles:
            raise FixedProfileRegistryError("Profile registry requires a non-empty profiles list.")
        return cls(
            version=version,
            profiles=tuple(FixedProfileRegistryEntry.from_dict(item) for item in raw_profiles),
            path=path,
        )

    @classmethod
    def load(cls, path: Path | str) -> "FixedProfileRegistry":
        registry_path = Path(path)
        if not registry_path.exists():
            raise FixedProfileRegistryError(f"Profile registry does not exist: {registry_path}.")
        try:
            data = json.loads(registry_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise FixedProfileRegistryError(f"Could not read profile registry: {exc}") from exc
        return cls.from_dict(data, path=registry_path)

    def match_exact_physical_size(
        self,
        *,
        physical_width: int,
        physical_height: int,
        coordinate_mode: str,
    ) -> tuple[FixedProfileRegistryEntry, ...]:
        width = _positive_int(physical_width, "physical_width")
        height = _positive_int(physical_height, "physical_height")
        mode = _require_text(coordinate_mode, "coordinate_mode").lower()
        return tuple(
            entry
            for entry in self.profiles
            if entry.physical_client_width == width
            and entry.physical_client_height == height
            and entry.coordinate_mode == mode
        )

    def entries_for_profile_path(self, path: Path | str) -> tuple[FixedProfileRegistryEntry, ...]:
        normalized = _normalize_path_for_match(path)
        return tuple(entry for entry in self.profiles if _normalize_path_for_match(entry.fixed_profile) == normalized)


@dataclass(frozen=True, slots=True)
class ProfileGeometryInspection:
    candidate: GameWindowCandidate | None
    status: str
    raw_client_width: int | None
    raw_client_height: int | None
    physical_client_width: int | None
    physical_client_height: int | None
    dpi_scale: float | None
    physical_size_source: str
    matches: tuple[FixedProfileRegistryEntry, ...]
    selected_profile: FixedProfileRegistryEntry | None = None
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "message": self.message,
            "raw_client_width": self.raw_client_width,
            "raw_client_height": self.raw_client_height,
            "physical_client_width": self.physical_client_width,
            "physical_client_height": self.physical_client_height,
            "dpi_scale": self.dpi_scale,
            "physical_size_source": self.physical_size_source,
            "candidate": self.candidate.to_dict() if self.candidate is not None else None,
            "matches": [entry.to_dict() for entry in self.matches],
            "selected_profile": self.selected_profile.to_dict() if self.selected_profile is not None else None,
        }


def inspect_profile_geometry(
    *,
    title_contains: str,
    registry: FixedProfileRegistry,
    coordinate_mode: str,
    window_provider: WindowProvider,
) -> ProfileGeometryInspection:
    finder = GameWindowFinder(window_provider)
    result = finder.find(GameWindowSearchQuery(title_contains=(title_contains,)))
    if result.status != "found" or result.selected is None:
        return ProfileGeometryInspection(
            candidate=None,
            status=result.status,
            raw_client_width=None,
            raw_client_height=None,
            physical_client_width=None,
            physical_client_height=None,
            dpi_scale=None,
            physical_size_source="unavailable",
            matches=(),
            message=result.message,
        )

    candidate = result.selected
    raw_width = candidate.client_bounds.width
    raw_height = candidate.client_bounds.height
    dpi_scale = _dpi_scale(candidate)
    physical_width, physical_height, source = infer_physical_client_size(
        candidate=candidate,
        registry=registry,
        coordinate_mode=coordinate_mode,
    )
    matches = registry.match_exact_physical_size(
        physical_width=physical_width,
        physical_height=physical_height,
        coordinate_mode=coordinate_mode,
    )
    if len(matches) == 1:
        status = "matched"
        selected = matches[0]
        message = "Exactly one fixed profile matches the physical client size."
    elif len(matches) > 1:
        status = "ambiguous"
        selected = None
        message = "Multiple fixed profiles match the physical client size."
    else:
        status = "no_match"
        selected = None
        message = "No fixed profile matches the physical client size."
    return ProfileGeometryInspection(
        candidate=candidate,
        status=status,
        raw_client_width=raw_width,
        raw_client_height=raw_height,
        physical_client_width=physical_width,
        physical_client_height=physical_height,
        dpi_scale=dpi_scale,
        physical_size_source=source,
        matches=matches,
        selected_profile=selected,
        message=message,
    )


def infer_physical_client_size(
    *,
    candidate: GameWindowCandidate,
    registry: FixedProfileRegistry,
    coordinate_mode: str,
) -> tuple[int, int, str]:
    raw_width = candidate.client_bounds.width
    raw_height = candidate.client_bounds.height
    raw_matches = registry.match_exact_physical_size(
        physical_width=raw_width,
        physical_height=raw_height,
        coordinate_mode=coordinate_mode,
    )
    if raw_matches:
        return (raw_width, raw_height, "raw_client_size")
    scale = _dpi_scale(candidate)
    if scale is not None and scale > 0:
        estimated_width = int(round(raw_width * scale))
        estimated_height = int(round(raw_height * scale))
        estimated_matches = registry.match_exact_physical_size(
            physical_width=estimated_width,
            physical_height=estimated_height,
            coordinate_mode=coordinate_mode,
        )
        if estimated_matches:
            return (estimated_width, estimated_height, "logical_client_size_times_dpi_scale")
    return (raw_width, raw_height, "raw_client_size_unmatched")


def _dpi_scale(candidate: GameWindowCandidate) -> float | None:
    raw = candidate.metadata.get("dpi_scale")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw > 0:
        return float(raw)
    hwnd_dpi = candidate.metadata.get("hwnd_dpi")
    if isinstance(hwnd_dpi, (int, float)) and not isinstance(hwnd_dpi, bool) and hwnd_dpi > 0:
        return float(hwnd_dpi) / 96.0
    return None


def _require_text(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FixedProfileRegistryError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _positive_int(value: object, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise FixedProfileRegistryError(f"{field_name} must be a positive integer.")
    return value


def _parse_digit_template_min_confidence(value: object) -> dict[str, float]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise FixedProfileRegistryError("digit_template_min_confidence must be a target-to-threshold object.")
    parsed: dict[str, float] = {}
    for raw_target, raw_threshold in value.items():
        target_id = _require_text(raw_target, "digit_template_min_confidence target_id")
        if isinstance(raw_threshold, bool) or not isinstance(raw_threshold, (int, float)):
            raise FixedProfileRegistryError(
                f"digit_template_min_confidence for {target_id} must be a number from 0.50 to 1.00."
            )
        threshold = float(raw_threshold)
        if threshold < 0.50 or threshold > 1.00:
            raise FixedProfileRegistryError(
                f"digit_template_min_confidence for {target_id} must be between 0.50 and 1.00."
            )
        parsed[target_id] = threshold
    return parsed


def _normalize_path_for_match(path: Path | str) -> str:
    return Path(path).as_posix().lower()
