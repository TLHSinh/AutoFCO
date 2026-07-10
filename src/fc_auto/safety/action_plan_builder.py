from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from fc_auto.domain.errors import ActionPlanBuildError, ActionRequestBuildError
from fc_auto.safety.action_request_builder import (
    SemanticActionRequest,
    SemanticActionRequestBuilder,
)
from fc_auto.safety.region_guard import RegionGuard, SafeRegion


BUY_PLAN_ACTIONS = (
    ("buy.open_dialog", "Open the BUY dialog from the manually prepared favorite page."),
    ("buy.read_max_price", "Read LastMaxPrice from the BUY maximum price region."),
    ("buy.cancel_order", "Cancel/reopen path when BUY max price is unchanged."),
    ("buy.open_dialog", "Reopen the BUY dialog for monitoring."),
    ("buy.read_max_price", "Read CurrentMaxPrice from the BUY maximum price region."),
    ("buy.price_input", "Verify or target the BUY price input after a Max Price reset."),
    ("buy.quantity_input", "Target the BUY quantity input if quantity adjustment is needed."),
    ("buy.confirm_order", "Confirm the BUY order."),
    ("buy.verify_order_table_last_row", "Verify the BUY pending-order table last row."),
)
SELL_PLAN_ACTIONS = (
    ("sell.open_dialog", "Open the SELL dialog from the manually prepared favorite page."),
    ("sell.read_min_price", "Read LastMinPrice from the SELL minimum price region."),
    ("sell.cancel_order", "Cancel/reopen path when SELL min price is unchanged."),
    ("sell.open_dialog", "Reopen the SELL dialog for monitoring."),
    ("sell.read_min_price", "Read CurrentMinPrice from the SELL minimum price region."),
    ("sell.price_input", "Verify or target the SELL price input after a Min Price reset."),
    ("sell.quantity_input", "Target the SELL quantity input if quantity adjustment is needed."),
    ("sell.confirm_order", "Confirm the SELL order."),
    ("sell.verify_order_table_first_row", "Verify the SELL pending-order table first row."),
)
REGION_FIRST_PLAN_METADATA = {
    "user_precondition": "favorite_page_already_open",
    "manual_start": True,
    "does_not_navigate_to_favorite_page": True,
    "does_not_search_players": True,
    "click_source": "semantic_region_center",
    "template_role": "evidence_only",
    "ocr_role": "future_price_data",
}


@dataclass(frozen=True, slots=True)
class SemanticActionPlanStep:
    index: int
    semantic_action: str
    purpose: str
    request: SemanticActionRequest
    note: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.index, int) or isinstance(self.index, bool) or self.index < 1:
            raise ActionPlanBuildError("Plan step index must be a positive integer.")
        object.__setattr__(self, "semantic_action", _normalize_required(self.semantic_action, "semantic_action"))
        object.__setattr__(self, "purpose", _normalize_required(self.purpose, "purpose"))
        if self.note is not None:
            object.__setattr__(self, "note", _normalize_required(self.note, "note"))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "semantic_action": self.semantic_action,
            "purpose": self.purpose,
            "request": self.request.to_dict(),
            "note": self.note,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class SemanticActionPlan:
    workflow_type: str
    favorite_row: int
    steps: tuple[SemanticActionPlanStep, ...]
    reset_window_expression: str | None = None
    dry_run: bool = True
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        workflow_type = _normalize_workflow_type(self.workflow_type)
        object.__setattr__(self, "workflow_type", workflow_type)
        if not isinstance(self.favorite_row, int) or isinstance(self.favorite_row, bool) or self.favorite_row < 1:
            raise ActionPlanBuildError("Favorite row must be a positive integer.")
        if not self.steps:
            raise ActionPlanBuildError("Semantic action plan requires at least one step.")
        if self.reset_window_expression is not None:
            object.__setattr__(
                self,
                "reset_window_expression",
                _normalize_required(self.reset_window_expression, "reset_window_expression"),
            )
        object.__setattr__(self, "steps", tuple(self.steps))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def semantic_actions(self) -> tuple[str, ...]:
        return tuple(step.semantic_action for step in self.steps)

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_type": self.workflow_type,
            "favorite_row": self.favorite_row,
            "reset_window_expression": self.reset_window_expression,
            "dry_run": self.dry_run,
            "created_at": self.created_at.isoformat(),
            "steps": [step.to_dict() for step in self.steps],
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class SemanticActionPlanBuilder:
    request_builder: SemanticActionRequestBuilder = field(default_factory=SemanticActionRequestBuilder)
    clock: Callable[[], datetime] = field(default_factory=lambda: lambda: datetime.now(timezone.utc))

    def build_buy_plan(
        self,
        regions: Mapping[str, SafeRegion] | RegionGuard,
        *,
        favorite_row: int,
        reset_window_expression: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SemanticActionPlan:
        return self.build_plan(
            "BUY",
            regions,
            favorite_row=favorite_row,
            reset_window_expression=reset_window_expression,
            metadata=metadata,
        )

    def build_sell_plan(
        self,
        regions: Mapping[str, SafeRegion] | RegionGuard,
        *,
        favorite_row: int,
        reset_window_expression: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SemanticActionPlan:
        return self.build_plan(
            "SELL",
            regions,
            favorite_row=favorite_row,
            reset_window_expression=reset_window_expression,
            metadata=metadata,
        )

    def build_plan(
        self,
        workflow_type: str,
        regions: Mapping[str, SafeRegion] | RegionGuard,
        *,
        favorite_row: int,
        reset_window_expression: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SemanticActionPlan:
        clean_workflow_type = _normalize_workflow_type(workflow_type)
        clean_row = self._validate_favorite_row(favorite_row)
        action_specs = self._action_specs(clean_workflow_type, clean_row)
        plan_metadata = self._build_plan_metadata(clean_workflow_type, clean_row, metadata)
        steps = tuple(
            self._build_step(index, action, purpose, regions, plan_metadata)
            for index, (action, purpose) in enumerate(action_specs, start=1)
        )
        return SemanticActionPlan(
            workflow_type=clean_workflow_type,
            favorite_row=clean_row,
            reset_window_expression=reset_window_expression,
            dry_run=True,
            created_at=self.clock(),
            steps=steps,
            metadata=plan_metadata,
        )

    def _build_step(
        self,
        index: int,
        semantic_action: str,
        purpose: str,
        regions: Mapping[str, SafeRegion] | RegionGuard,
        plan_metadata: dict[str, Any],
    ) -> SemanticActionPlanStep:
        step_metadata = {
            "step_index": index,
            "plan_metadata": deepcopy(plan_metadata),
            "click_source": plan_metadata["click_source"],
            "template_role": plan_metadata["template_role"],
            "ocr_role": plan_metadata["ocr_role"],
        }
        try:
            request = self.request_builder.build(
                semantic_action,
                regions,
                metadata=step_metadata,
            )
        except ActionRequestBuildError as exc:
            raise ActionPlanBuildError(
                f"Could not build plan step {index} for {semantic_action!r}: {exc}"
            ) from exc
        return SemanticActionPlanStep(
            index=index,
            semantic_action=semantic_action,
            purpose=purpose,
            request=request,
            metadata=step_metadata,
        )

    def _build_plan_metadata(
        self,
        workflow_type: str,
        favorite_row: int,
        metadata: dict[str, Any] | None,
    ) -> dict[str, Any]:
        plan_metadata = deepcopy(REGION_FIRST_PLAN_METADATA)
        plan_metadata["workflow_type"] = workflow_type
        plan_metadata["favorite_row"] = favorite_row
        if workflow_type == "BUY":
            plan_metadata["price_tracking"] = {
                "last_price_label": "LastMaxPrice",
                "current_price_label": "CurrentMaxPrice",
                "comparison": "CurrentMaxPrice != LastMaxPrice",
                "read_region_id": "B02",
            }
            plan_metadata["success_verification"] = {
                "table_row": "last",
                "region_id": "B08",
                "condition": "price == CurrentMaxPrice and quantity < 5",
            }
        else:
            plan_metadata["price_tracking"] = {
                "last_price_label": "LastMinPrice",
                "current_price_label": "CurrentMinPrice",
                "comparison": "CurrentMinPrice != LastMinPrice",
                "read_region_id": "S02",
            }
            plan_metadata["success_verification"] = {
                "table_row": "first",
                "region_id": "S08",
                "condition": "price == CurrentMinPrice and quantity < 3",
            }
        if metadata:
            plan_metadata.update(deepcopy(metadata))
        return plan_metadata

    def _action_specs(self, workflow_type: str, favorite_row: int) -> tuple[tuple[str, str], ...]:
        favorite_action = (
            f"favorite.select_row_{favorite_row}",
            f"Select favorite-list row {favorite_row}.",
        )
        if workflow_type == "BUY":
            return (favorite_action, *BUY_PLAN_ACTIONS)
        if workflow_type == "SELL":
            return (favorite_action, *SELL_PLAN_ACTIONS)
        raise ActionPlanBuildError(f"Unknown workflow type {workflow_type!r}.")

    def _validate_favorite_row(self, favorite_row: int) -> int:
        if not isinstance(favorite_row, int) or isinstance(favorite_row, bool) or favorite_row < 1:
            raise ActionPlanBuildError("Favorite row must be a positive integer.")
        return favorite_row


def _normalize_workflow_type(value: object) -> str:
    workflow_type = _normalize_required(value, "workflow_type").upper()
    if workflow_type not in {"BUY", "SELL"}:
        raise ActionPlanBuildError(f"Unknown workflow type {workflow_type!r}.")
    return workflow_type


def _normalize_required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ActionPlanBuildError(f"{field_name} must be a non-empty string.")
    return value.strip()
