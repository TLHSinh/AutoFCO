from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from fc_auto.domain.errors import ActionRegionMapError
from fc_auto.safety.region_guard import RegionGuard, SafeRegion


DEFAULT_ACTION_REGION_MAPPINGS: tuple[dict[str, Any], ...] = (
    {
        "action": "favorite.select_row_1",
        "region_id": "R02",
        "action_type": "click",
        "workflow_type": "favorite",
        "description": "Select the first configured favorite-list row reference.",
        "expected_usage": ("click", "click_guard"),
    },
    {
        "action": "favorite.select_row_2",
        "region_id": "R03",
        "action_type": "click",
        "workflow_type": "favorite",
        "description": "Select the second favorite-list row reference.",
        "expected_usage": ("click_reference",),
    },
    {
        "action": "buy.open_dialog",
        "region_id": "R04",
        "action_type": "click",
        "workflow_type": "BUY",
        "description": "Open the BUY dialog from the favorite-player page.",
        "expected_usage": ("click", "template"),
    },
    {
        "action": "sell.open_dialog",
        "region_id": "R05",
        "action_type": "click",
        "workflow_type": "SELL",
        "description": "Open the SELL dialog from the favorite-player page.",
        "expected_usage": ("click", "template"),
    },
    {
        "action": "buy.window",
        "region_id": "B01",
        "action_type": "vision",
        "workflow_type": "BUY",
        "description": "BUY dialog bounds.",
        "expected_usage": ("vision", "click_guard"),
    },
    {
        "action": "buy.read_max_price",
        "region_id": "B02",
        "action_type": "ocr",
        "workflow_type": "BUY",
        "description": "Read the BUY maximum price region.",
        "expected_usage": ("ocr",),
    },
    {
        "action": "buy.price_input",
        "region_id": "B03",
        "action_type": "click",
        "workflow_type": "BUY",
        "description": "BUY price input field.",
        "expected_usage": ("click", "ocr"),
    },
    {
        "action": "buy.quantity_input",
        "region_id": "B04",
        "action_type": "click",
        "workflow_type": "BUY",
        "description": "BUY quantity input field.",
        "expected_usage": ("click", "ocr"),
    },
    {
        "action": "buy.confirm_order",
        "region_id": "B05",
        "action_type": "click",
        "workflow_type": "BUY",
        "description": "Confirm BUY order.",
        "expected_usage": ("click", "template"),
    },
    {
        "action": "buy.cancel_order",
        "region_id": "B06",
        "action_type": "click",
        "workflow_type": "BUY",
        "description": "Cancel or close the BUY dialog.",
        "expected_usage": ("click", "template"),
    },
    {
        "action": "buy.verify_order_table",
        "region_id": "B07",
        "action_type": "ocr",
        "workflow_type": "BUY",
        "description": "Verify BUY pending-order table.",
        "expected_usage": ("ocr", "success_verification"),
    },
    {
        "action": "buy.verify_order_table_last_row",
        "region_id": "B08",
        "action_type": "ocr",
        "workflow_type": "BUY",
        "description": "Verify the last valid BUY order-table row.",
        "expected_usage": ("ocr", "success_verification"),
    },
    {
        "action": "sell.window",
        "region_id": "S01",
        "action_type": "vision",
        "workflow_type": "SELL",
        "description": "SELL dialog bounds.",
        "expected_usage": ("vision", "click_guard"),
    },
    {
        "action": "sell.read_min_price",
        "region_id": "S02",
        "action_type": "ocr",
        "workflow_type": "SELL",
        "description": "Read the SELL minimum price region.",
        "expected_usage": ("ocr",),
    },
    {
        "action": "sell.price_input",
        "region_id": "S03",
        "action_type": "click",
        "workflow_type": "SELL",
        "description": "SELL price input field.",
        "expected_usage": ("click", "ocr"),
    },
    {
        "action": "sell.quantity_input",
        "region_id": "S04",
        "action_type": "click",
        "workflow_type": "SELL",
        "description": "SELL quantity input field.",
        "expected_usage": ("click", "ocr"),
    },
    {
        "action": "sell.confirm_order",
        "region_id": "S05",
        "action_type": "click",
        "workflow_type": "SELL",
        "description": "Confirm SELL order.",
        "expected_usage": ("click", "template"),
    },
    {
        "action": "sell.cancel_order",
        "region_id": "S06",
        "action_type": "click",
        "workflow_type": "SELL",
        "description": "Cancel or close the SELL dialog.",
        "expected_usage": ("click", "template"),
    },
    {
        "action": "sell.verify_order_table",
        "region_id": "S07",
        "action_type": "ocr",
        "workflow_type": "SELL",
        "description": "Verify SELL pending-order table.",
        "expected_usage": ("ocr", "success_verification"),
    },
    {
        "action": "sell.verify_order_table_first_row",
        "region_id": "S08",
        "action_type": "ocr",
        "workflow_type": "SELL",
        "description": "Verify the first SELL order-table row.",
        "expected_usage": ("ocr", "success_verification"),
    },
)


@dataclass(frozen=True, slots=True)
class ActionRegionMapping:
    action: str
    region_id: str
    action_type: str | None = None
    workflow_type: str | None = None
    description: str | None = None
    expected_usage: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "action", _normalize_required(self.action, "action"))
        object.__setattr__(self, "region_id", _normalize_required(self.region_id, "region_id"))
        if self.action_type is not None:
            object.__setattr__(self, "action_type", _normalize_required(self.action_type, "action_type"))
        if self.workflow_type is not None:
            object.__setattr__(
                self,
                "workflow_type",
                _normalize_required(self.workflow_type, "workflow_type"),
            )
        if self.description is not None and not isinstance(self.description, str):
            raise ActionRegionMapError("Mapping description must be a string when provided.")
        object.__setattr__(self, "expected_usage", self._normalize_usage(self.expected_usage))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> ActionRegionMapping:
        if not isinstance(data, Mapping):
            raise ActionRegionMapError("Action-region mapping must be a mapping.")
        try:
            return cls(
                action=data["action"],
                region_id=data["region_id"],
                action_type=data.get("action_type"),
                workflow_type=data.get("workflow_type"),
                description=data.get("description"),
                expected_usage=tuple(data.get("expected_usage", ())),
                metadata=dict(data.get("metadata", {})),
            )
        except KeyError as exc:
            raise ActionRegionMapError(f"Action-region mapping is missing {exc.args[0]!r}.") from exc

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "region_id": self.region_id,
            "action_type": self.action_type,
            "workflow_type": self.workflow_type,
            "description": self.description,
            "expected_usage": list(self.expected_usage),
            "metadata": deepcopy(self.metadata),
        }

    def _normalize_usage(self, usage: Iterable[str]) -> tuple[str, ...]:
        result: list[str] = []
        for item in usage:
            result.append(_normalize_required(item, "expected_usage"))
        return tuple(dict.fromkeys(result))


@dataclass(slots=True)
class SemanticActionRegionMapper:
    mappings: Mapping[str, str | ActionRegionMapping | Mapping[str, Any]] | Iterable[ActionRegionMapping | Mapping[str, Any]] = field(
        default_factory=lambda: DEFAULT_ACTION_REGION_MAPPINGS
    )

    def __post_init__(self) -> None:
        self.mappings = self._normalize_mappings(self.mappings)

    @classmethod
    def default(cls) -> SemanticActionRegionMapper:
        return cls()

    def resolve_region_id(self, action: str) -> str:
        return self.get_mapping(action).region_id

    def get_mapping(self, action: str) -> ActionRegionMapping:
        normalized_action = _normalize_required(action, "action")
        try:
            return self.mappings[normalized_action]
        except KeyError as exc:
            raise ActionRegionMapError(f"Unknown semantic action {normalized_action!r}.") from exc

    def resolve_region(
        self,
        action: str,
        regions: Mapping[str, SafeRegion] | RegionGuard,
    ) -> SafeRegion:
        region_id = self.resolve_region_id(action)
        if isinstance(regions, RegionGuard):
            try:
                return regions.get_region(region_id)
            except Exception as exc:
                raise ActionRegionMapError(
                    f"Mapped region {region_id!r} for action {action!r} is not loaded."
                ) from exc
        try:
            return regions[region_id]
        except KeyError as exc:
            raise ActionRegionMapError(
                f"Mapped region {region_id!r} for action {action!r} is not loaded."
            ) from exc

    def validate_regions(self, regions: Mapping[str, SafeRegion] | RegionGuard) -> None:
        missing = [
            mapping.region_id
            for mapping in self.mappings.values()
            if not self._has_region(regions, mapping.region_id)
        ]
        if missing:
            missing_text = ", ".join(dict.fromkeys(missing))
            raise ActionRegionMapError(f"Mapped region IDs are not loaded: {missing_text}.")

    def to_dict(self) -> dict[str, Any]:
        return {action: mapping.to_dict() for action, mapping in self.mappings.items()}

    def _normalize_mappings(
        self,
        mappings: Mapping[str, str | ActionRegionMapping | Mapping[str, Any]] | Iterable[ActionRegionMapping | Mapping[str, Any]],
    ) -> dict[str, ActionRegionMapping]:
        normalized: dict[str, ActionRegionMapping] = {}
        if isinstance(mappings, Mapping):
            iterator = self._iter_mapping_items(mappings)
        else:
            iterator = self._iter_sequence_items(mappings)

        for mapping in iterator:
            if mapping.action in normalized:
                raise ActionRegionMapError(f"Duplicate semantic action {mapping.action!r}.")
            normalized[mapping.action] = mapping
        if not normalized:
            raise ActionRegionMapError("At least one action-region mapping is required.")
        return normalized

    def _iter_mapping_items(
        self,
        mappings: Mapping[str, str | ActionRegionMapping | Mapping[str, Any]],
    ) -> Iterable[ActionRegionMapping]:
        for action, value in mappings.items():
            if isinstance(value, ActionRegionMapping):
                if value.action != _normalize_required(action, "action"):
                    raise ActionRegionMapError("Mapping key and mapping action must match.")
                yield value
            elif isinstance(value, str):
                yield ActionRegionMapping(action=action, region_id=value)
            elif isinstance(value, Mapping):
                data = dict(value)
                data.setdefault("action", action)
                yield ActionRegionMapping.from_mapping(data)
            else:
                raise ActionRegionMapError(
                    f"Unsupported mapping value for action {action!r}: {type(value).__name__}."
                )

    def _iter_sequence_items(
        self,
        mappings: Iterable[ActionRegionMapping | Mapping[str, Any]],
    ) -> Iterable[ActionRegionMapping]:
        for value in mappings:
            if isinstance(value, ActionRegionMapping):
                yield value
            elif isinstance(value, Mapping):
                yield ActionRegionMapping.from_mapping(value)
            else:
                raise ActionRegionMapError(
                    f"Unsupported action-region mapping: {type(value).__name__}."
                )

    def _has_region(self, regions: Mapping[str, SafeRegion] | RegionGuard, region_id: str) -> bool:
        if isinstance(regions, RegionGuard):
            return regions.has_region(region_id)
        return region_id in regions


def _normalize_required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ActionRegionMapError(f"{field_name} must be a non-empty string.")
    return value.strip()
