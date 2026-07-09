from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field


REGION_CONSTRAINED_DETECTION_REQUIRED = True
POPUP_DETECTION_IN_SCOPE = False
FUTURE_POPUP_TARGETS = ("success_popup", "error_popup")


@dataclass(frozen=True, slots=True)
class UiDetectionTarget:
    target_id: str
    target_type: str
    template_filenames: tuple[str, ...]
    search_region_ids: tuple[str, ...]
    fallback_region_ids: tuple[str, ...] = ()
    parent_context: str | None = None
    description: str = ""
    notes: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_id", _normalize_required(self.target_id, "target_id"))
        object.__setattr__(self, "target_type", _normalize_required(self.target_type, "target_type"))
        object.__setattr__(
            self,
            "template_filenames",
            _normalize_tuple(self.template_filenames, "template_filenames"),
        )
        object.__setattr__(
            self,
            "search_region_ids",
            _normalize_tuple(self.search_region_ids, "search_region_ids"),
        )
        object.__setattr__(
            self,
            "fallback_region_ids",
            _normalize_optional_tuple(self.fallback_region_ids, "fallback_region_ids"),
        )
        if self.parent_context is not None:
            object.__setattr__(
                self,
                "parent_context",
                _normalize_required(self.parent_context, "parent_context"),
            )
        if self.description:
            object.__setattr__(self, "description", self.description.strip())
        object.__setattr__(self, "notes", _normalize_optional_tuple(self.notes, "notes"))

    def all_region_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys((*self.search_region_ids, *self.fallback_region_ids)))

    def to_dict(self) -> dict[str, object]:
        return {
            "target_id": self.target_id,
            "target_type": self.target_type,
            "template_filenames": list(self.template_filenames),
            "search_region_ids": list(self.search_region_ids),
            "fallback_region_ids": list(self.fallback_region_ids),
            "parent_context": self.parent_context,
            "description": self.description,
            "notes": list(self.notes),
        }


def _normalize_required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _normalize_tuple(values: Iterable[str], field_name: str) -> tuple[str, ...]:
    normalized = _normalize_optional_tuple(values, field_name)
    if not normalized:
        raise ValueError(f"{field_name} must contain at least one value.")
    return normalized


def _normalize_optional_tuple(values: Iterable[str], field_name: str) -> tuple[str, ...]:
    result = tuple(_normalize_required(value, field_name) for value in values)
    if len(result) != len(set(result)):
        raise ValueError(f"{field_name} must not contain duplicate values.")
    return result


DEFAULT_UI_DETECTION_TARGETS: tuple[UiDetectionTarget, ...] = (
    UiDetectionTarget(
        target_id="favorite_page",
        target_type="state",
        template_filenames=("buy_button.png", "sell_button.png"),
        search_region_ids=("R04", "R05"),
        fallback_region_ids=("R01",),
        description="Favorite-player page evidence from the BUY and SELL open buttons.",
        notes=(
            "Both button evidences are region-constrained to the favorite page controls.",
            "Use R01 as a review fallback if a button template is larger than its button region.",
        ),
    ),
    UiDetectionTarget(
        target_id="buy_window",
        target_type="state",
        template_filenames=("buy_window.png",),
        search_region_ids=("B01",),
        description="BUY dialog window evidence.",
    ),
    UiDetectionTarget(
        target_id="sell_window",
        target_type="state",
        template_filenames=("sell_window.png",),
        search_region_ids=("S01",),
        description="SELL dialog window evidence.",
    ),
    UiDetectionTarget(
        target_id="buy_open_button",
        target_type="control",
        template_filenames=("buy_button.png",),
        search_region_ids=("R04",),
        fallback_region_ids=("R01",),
        parent_context="favorite_page",
        description="BUY open button on the favorite-player page.",
        notes=("Use R01 as a review fallback if the template is larger than R04.",),
    ),
    UiDetectionTarget(
        target_id="sell_open_button",
        target_type="control",
        template_filenames=("sell_button.png",),
        search_region_ids=("R05",),
        fallback_region_ids=("R01",),
        parent_context="favorite_page",
        description="SELL open button on the favorite-player page.",
        notes=("Use R01 as a review fallback if the template is larger than R05.",),
    ),
    UiDetectionTarget(
        target_id="buy_confirm_button",
        target_type="control",
        template_filenames=("buy_confirm_button.png",),
        search_region_ids=("B05",),
        fallback_region_ids=("B01",),
        parent_context="buy_window",
        description="BUY confirmation button inside the BUY dialog.",
        notes=("Use B01 as the parent-region fallback if the template is larger than B05.",),
    ),
    UiDetectionTarget(
        target_id="buy_cancel_button",
        target_type="control",
        template_filenames=("buy_cancel_button.png",),
        search_region_ids=("B06",),
        fallback_region_ids=("B01",),
        parent_context="buy_window",
        description="BUY cancel button inside the BUY dialog.",
        notes=("Use B01 as the parent-region fallback if the template is larger than B06.",),
    ),
    UiDetectionTarget(
        target_id="sell_confirm_button",
        target_type="control",
        template_filenames=("sell_confirm_button.png",),
        search_region_ids=("S05",),
        fallback_region_ids=("S01",),
        parent_context="sell_window",
        description="SELL confirmation button inside the SELL dialog.",
        notes=("Use S01 as the parent-region fallback if the template is larger than S05.",),
    ),
    UiDetectionTarget(
        target_id="sell_cancel_button",
        target_type="control",
        template_filenames=("sell_cancel_button.png",),
        search_region_ids=("S06",),
        fallback_region_ids=("S01",),
        parent_context="sell_window",
        description="SELL cancel button inside the SELL dialog.",
        notes=("Use S01 as the parent-region fallback if the template is larger than S06.",),
    ),
)


def default_ui_detection_targets() -> tuple[UiDetectionTarget, ...]:
    return DEFAULT_UI_DETECTION_TARGETS


def detection_target_by_id(target_id: str) -> UiDetectionTarget:
    clean_target_id = _normalize_required(target_id, "target_id")
    for target in DEFAULT_UI_DETECTION_TARGETS:
        if target.target_id == clean_target_id:
            return target
    raise ValueError(f"Unknown UI detection target {clean_target_id!r}.")


def required_template_filenames(
    targets: Iterable[UiDetectionTarget] = DEFAULT_UI_DETECTION_TARGETS,
) -> tuple[str, ...]:
    filenames: list[str] = []
    for target in targets:
        filenames.extend(target.template_filenames)
    return tuple(dict.fromkeys(filenames))


def required_region_ids(
    targets: Iterable[UiDetectionTarget] = DEFAULT_UI_DETECTION_TARGETS,
) -> tuple[str, ...]:
    region_ids: list[str] = []
    for target in targets:
        region_ids.extend(target.all_region_ids())
    return tuple(dict.fromkeys(region_ids))


def scope_to_dict(
    targets: Iterable[UiDetectionTarget] = DEFAULT_UI_DETECTION_TARGETS,
) -> dict[str, object]:
    return {
        "region_constrained_detection_required": REGION_CONSTRAINED_DETECTION_REQUIRED,
        "popup_detection_in_scope": POPUP_DETECTION_IN_SCOPE,
        "future_popup_targets": list(FUTURE_POPUP_TARGETS),
        "targets": [target.to_dict() for target in targets],
    }
