from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from pathlib import Path
from typing import Any

from fc_auto.domain.errors import RegionConfigError, SafetyGuardError
from fc_auto.safety.region_guard import RegionGuard, SafeRegion


class RegionConfigLoader:
    """Load configured rectangular regions into safety-layer SafeRegion objects."""

    def load_from_path(self, path: Path | str) -> dict[str, SafeRegion]:
        config_path = Path(path)
        if not config_path.exists():
            raise RegionConfigError(f"Region config file does not exist: {config_path}.")
        if not config_path.is_file():
            raise RegionConfigError(f"Region config path is not a file: {config_path}.")
        return self.load_from_dict(self._load_yaml(config_path), source_path=str(config_path))

    def load_from_dict(
        self,
        data: Mapping[str, Any],
        *,
        source_path: str | None = None,
    ) -> dict[str, SafeRegion]:
        if not isinstance(data, Mapping):
            raise RegionConfigError("Region config must be a mapping.")

        regions: dict[str, SafeRegion] = {}
        for raw_region in self._iter_region_definitions(data):
            region_id, region_data = raw_region
            if region_id in regions:
                raise RegionConfigError(f"Duplicate region id {region_id!r}.")
            regions[region_id] = self._to_safe_region(
                region_id,
                region_data,
                source_path=source_path,
            )

        if not regions:
            raise RegionConfigError("Region config does not contain any regions.")
        return regions

    def load_guard_from_path(self, path: Path | str) -> RegionGuard:
        return RegionGuard(self.load_from_path(path))

    def load_guard_from_dict(self, data: Mapping[str, Any]) -> RegionGuard:
        return RegionGuard(self.load_from_dict(data))

    def _iter_region_definitions(
        self,
        data: Mapping[str, Any],
    ) -> Iterable[tuple[str, Mapping[str, Any]]]:
        if isinstance(data.get("screens"), Mapping):
            yield from self._iter_screen_regions(data["screens"])
            return

        if isinstance(data.get("regions"), Mapping):
            yield from self._iter_mapping_regions(data["regions"])
            return

        if isinstance(data.get("regions"), list):
            yield from self._iter_list_regions(data["regions"])
            return

        yield from self._iter_mapping_regions(data)

    def _iter_screen_regions(
        self,
        screens: Mapping[str, Any],
    ) -> Iterable[tuple[str, Mapping[str, Any]]]:
        for screen_id, screen_data in screens.items():
            if not isinstance(screen_data, Mapping):
                raise RegionConfigError(f"Screen {screen_id!r} must be a mapping.")
            screen_regions = screen_data.get("regions")
            if screen_regions is None:
                continue
            if not isinstance(screen_regions, Mapping):
                raise RegionConfigError(f"Screen {screen_id!r} regions must be a mapping.")
            for region_id, region_data in screen_regions.items():
                if not isinstance(region_data, Mapping):
                    raise RegionConfigError(f"Region {region_id!r} must be a mapping.")
                enriched = deepcopy(dict(region_data))
                enriched.setdefault("screen_id", screen_id)
                yield self._normalize_region_id(region_id), enriched

    def _iter_mapping_regions(
        self,
        regions: Mapping[str, Any],
    ) -> Iterable[tuple[str, Mapping[str, Any]]]:
        for region_id, region_data in regions.items():
            if not isinstance(region_data, Mapping):
                raise RegionConfigError(f"Region {region_id!r} must be a mapping.")
            yield self._normalize_region_id(region_id), region_data

    def _iter_list_regions(self, regions: list[Any]) -> Iterable[tuple[str, Mapping[str, Any]]]:
        for index, region_data in enumerate(regions):
            if not isinstance(region_data, Mapping):
                raise RegionConfigError(f"Region at index {index} must be a mapping.")
            raw_region_id = region_data.get("region_id") or region_data.get("id")
            if raw_region_id is None:
                raise RegionConfigError(f"Region at index {index} is missing region id.")
            yield self._normalize_region_id(raw_region_id), region_data

    def _to_safe_region(
        self,
        region_id: str,
        data: Mapping[str, Any],
        *,
        source_path: str | None,
    ) -> SafeRegion:
        self._validate_required_fields(region_id, data)
        metadata = self._build_metadata(region_id, data, source_path=source_path)
        try:
            return SafeRegion(
                region_id=region_id,
                x=self._required_int(region_id, data, "x"),
                y=self._required_int(region_id, data, "y"),
                width=self._required_int(region_id, data, "width"),
                height=self._required_int(region_id, data, "height"),
                metadata=metadata,
            )
        except SafetyGuardError as exc:
            raise RegionConfigError(f"Region {region_id!r} has invalid bounds: {exc}") from exc

    def _validate_required_fields(self, region_id: str, data: Mapping[str, Any]) -> None:
        for field_name in ("x", "y", "width", "height"):
            self._required_int(region_id, data, field_name)
        if "usage" not in data and "purpose" not in data and "description" not in data:
            raise RegionConfigError(
                f"Region {region_id!r} requires usage, purpose, or description metadata."
            )

    def _build_metadata(
        self,
        region_id: str,
        data: Mapping[str, Any],
        *,
        source_path: str | None,
    ) -> dict[str, Any]:
        metadata = deepcopy(dict(data.get("metadata", {})))
        for key in (
            "name",
            "aliases",
            "usage",
            "purpose",
            "description",
            "screen_id",
            "center",
            "click_point",
        ):
            if key in data:
                metadata[key] = deepcopy(data[key])
        metadata["region_id"] = region_id
        if source_path:
            metadata["source_path"] = source_path
        return metadata

    def _required_int(self, region_id: str, data: Mapping[str, Any], key: str) -> int:
        if key not in data:
            raise RegionConfigError(f"Region {region_id!r} is missing {key!r}.")
        value = data[key]
        if not isinstance(value, int) or isinstance(value, bool):
            raise RegionConfigError(f"Region {region_id!r} field {key!r} must be an integer.")
        return value

    def _normalize_region_id(self, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise RegionConfigError("Region id must be a non-empty string.")
        return value.strip()

    def _load_yaml(self, path: Path) -> Mapping[str, Any]:
        text = path.read_text(encoding="utf-8")
        try:
            import yaml  # type: ignore[import-not-found]
        except ModuleNotFoundError as exc:
            return _parse_simple_yaml(text)

        try:
            loaded = yaml.safe_load(text)
        except OSError as exc:
            raise RegionConfigError(f"Region config file cannot be read: {path}.") from exc
        except Exception as exc:
            raise RegionConfigError(f"Region config YAML is malformed: {path}.") from exc

        if not isinstance(loaded, Mapping):
            raise RegionConfigError("Region config YAML must load to a mapping.")
        return loaded


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    lines = _yaml_lines(text)
    if not lines:
        return {}
    parsed, index = _parse_yaml_block(lines, 0, lines[0][0])
    if index != len(lines) or not isinstance(parsed, dict):
        raise RegionConfigError("Region config YAML uses unsupported syntax.")
    return parsed


def _yaml_lines(text: str) -> list[tuple[int, str]]:
    result: list[tuple[int, str]] = []
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        result.append((indent, line.strip()))
    return result


def _parse_yaml_block(
    lines: list[tuple[int, str]],
    index: int,
    indent: int,
) -> tuple[Any, int]:
    if index >= len(lines):
        return {}, index
    if lines[index][1].startswith("- "):
        return _parse_yaml_list(lines, index, indent)
    return _parse_yaml_mapping(lines, index, indent)


def _parse_yaml_mapping(
    lines: list[tuple[int, str]],
    index: int,
    indent: int,
) -> tuple[dict[str, Any], int]:
    mapping: dict[str, Any] = {}
    while index < len(lines):
        current_indent, content = lines[index]
        if current_indent < indent:
            break
        if current_indent > indent:
            raise RegionConfigError("Region config YAML has inconsistent indentation.")
        if content.startswith("- "):
            break

        key, separator, value = content.partition(":")
        if not separator:
            raise RegionConfigError("Region config YAML mapping entries require ':'.")
        clean_key = key.strip()
        clean_value = value.strip()
        if not clean_key:
            raise RegionConfigError("Region config YAML contains an empty key.")

        index += 1
        if clean_value:
            mapping[clean_key] = _coerce_scalar(clean_value)
            continue

        if index >= len(lines) or lines[index][0] <= current_indent:
            mapping[clean_key] = {}
            continue
        mapping[clean_key], index = _parse_yaml_block(lines, index, lines[index][0])

    return mapping, index


def _parse_yaml_list(
    lines: list[tuple[int, str]],
    index: int,
    indent: int,
) -> tuple[list[Any], int]:
    items: list[Any] = []
    while index < len(lines):
        current_indent, content = lines[index]
        if current_indent < indent:
            break
        if current_indent > indent:
            raise RegionConfigError("Region config YAML has inconsistent list indentation.")
        if not content.startswith("- "):
            break

        item_text = content[2:].strip()
        index += 1
        if not item_text:
            if index >= len(lines) or lines[index][0] <= current_indent:
                items.append({})
            else:
                item, index = _parse_yaml_block(lines, index, lines[index][0])
                items.append(item)
            continue
        if ":" in item_text and not item_text.startswith(("'", '"')):
            key, _, value = item_text.partition(":")
            item_mapping: dict[str, Any] = {key.strip(): _coerce_scalar(value.strip())}
            if index < len(lines) and lines[index][0] > current_indent:
                child, index = _parse_yaml_mapping(lines, index, lines[index][0])
                item_mapping.update(child)
            items.append(item_mapping)
            continue
        items.append(_coerce_scalar(item_text))
    return items, index


def _coerce_scalar(value: str) -> Any:
    stripped = value.strip()
    lowered = stripped.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    if lowered in {"null", "none"}:
        return None
    try:
        return int(stripped)
    except ValueError:
        try:
            return float(stripped)
        except ValueError:
            return stripped.strip('"').strip("'")
