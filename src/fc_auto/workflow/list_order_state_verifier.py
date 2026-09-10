from __future__ import annotations

from typing import Protocol

from fc_auto.workflow.buy_state_verifier import (
    BuyStateVerifier,
    FixedRegionTemplateReadiness,
    VerifiedWindowSnapshot,
)
from fc_auto.workflow.live_buy_models import LiveBuyWorkflowError
from fc_auto.workflow.live_list_order_models import ListOrderSide


class ListOrderUiReadinessProvider(Protocol):
    def list_order_page_ready(self, snapshot: VerifiedWindowSnapshot, reorder_target_id: str) -> bool:
        ...

    def order_confirm_button_ready(self, snapshot: VerifiedWindowSnapshot, side: ListOrderSide) -> bool:
        ...


class ListOrderTemplateReadiness(FixedRegionTemplateReadiness):
    """ROI-constrained visual evidence for the List Order page and its modal."""

    def list_order_page_ready(self, snapshot: VerifiedWindowSnapshot, reorder_target_id: str) -> bool:
        return self._match(snapshot, reorder_target_id, "reorder_button.png")

    def order_confirm_button_ready(self, snapshot: VerifiedWindowSnapshot, side: ListOrderSide) -> bool:
        if side == ListOrderSide.BUY:
            return self._match(snapshot, "buy.confirm_button", "buy_confirm_button.png")
        return self._match(snapshot, "sell.confirm_button", "sell_confirm_button.png")


class ListOrderStateVerifier(BuyStateVerifier):
    """Extends the established window/geometry verifier with List Order targets."""

    readiness_provider: ListOrderUiReadinessProvider | None

    def arm_for_list_order_handoff(
        self,
        *,
        hover_target_id: str,
        reorder_target_id: str,
        side: ListOrderSide,
    ) -> VerifiedWindowSnapshot:
        self._validate_required_list_order_targets(hover_target_id, reorder_target_id, side)
        snapshot = self._find_and_verify(expected_hwnd=None, require_foreground=False)
        self.armed_hwnd = snapshot.candidate.hwnd
        self.armed_candidate = snapshot.candidate
        return snapshot

    def list_order_page_ready(self, reorder_target_id: str) -> bool:
        provider = self.readiness_provider
        if provider is None or not hasattr(provider, "list_order_page_ready"):
            return False
        return bool(provider.list_order_page_ready(self.verify_window(), reorder_target_id))

    def order_confirm_button_ready(self, side: ListOrderSide) -> bool:
        provider = self.readiness_provider
        if provider is None or not hasattr(provider, "order_confirm_button_ready"):
            return False
        return bool(provider.order_confirm_button_ready(self.verify_window(), side))

    def _validate_required_list_order_targets(
        self,
        hover_target_id: str,
        reorder_target_id: str,
        side: ListOrderSide,
    ) -> None:
        report = self.profile.validate_profile()
        findings = {(item.category, item.target_id): item for item in report.findings}
        price_target = "buy.max_price" if side == ListOrderSide.BUY else "sell.min_price"
        row_target = "buy.order_table_last_row" if side == ListOrderSide.BUY else "sell.order_table_first_row"
        click_targets = (
            hover_target_id,
            reorder_target_id,
            "buy.max_price_click" if side == ListOrderSide.BUY else "sell.min_price_click",
            "buy.confirm_button" if side == ListOrderSide.BUY else "sell.confirm_button",
            "buy.cancel_button" if side == ListOrderSide.BUY else "sell.cancel_button",
        )
        for target_id in (price_target, row_target):
            finding = findings.get(("ocr_region", target_id))
            if finding is None or not finding.valid or finding.status != "ready":
                raise LiveBuyWorkflowError(f"Required List Order OCR target {target_id!r} is not READY.")
        for target_id in click_targets:
            finding = findings.get(("click_target", target_id))
            if finding is None or not finding.valid or finding.status != "ready":
                raise LiveBuyWorkflowError(f"Required List Order click target {target_id!r} is not READY.")
