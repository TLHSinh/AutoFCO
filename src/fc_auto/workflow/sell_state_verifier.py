from __future__ import annotations

from typing import Protocol

from fc_auto.workflow.buy_state_verifier import (
    BuyStateVerifier,
    FixedRegionTemplateReadiness,
    VerifiedWindowSnapshot,
)
from fc_auto.workflow.live_buy_models import LiveBuyWorkflowError


REQUIRED_SELL_OCR_TARGETS = ("sell.min_price", "sell.order_table_first_row")
REQUIRED_SELL_CLICK_TARGETS = (
    "favorite.sell_open_button",
    "sell.min_price_click",
    "sell.confirm_button",
    "sell.cancel_button",
)


class SellUiReadinessProvider(Protocol):
    def favorite_page_ready(self, snapshot: VerifiedWindowSnapshot) -> bool: ...

    def confirm_button_ready(self, snapshot: VerifiedWindowSnapshot) -> bool: ...


class FixedRegionSellTemplateReadiness(FixedRegionTemplateReadiness):
    """ROI-constrained Favorite/SELL evidence using existing template assets."""

    def favorite_page_ready(self, snapshot: VerifiedWindowSnapshot) -> bool:
        return self._match(snapshot, "favorite.sell_open_button", "sell_button.png")

    def confirm_button_ready(self, snapshot: VerifiedWindowSnapshot) -> bool:
        return self._match(snapshot, "sell.confirm_button", "sell_confirm_button.png")


class SellStateVerifier(BuyStateVerifier):
    """Applies the proven BUY window/geometry checks to calibrated SELL targets."""

    readiness_provider: SellUiReadinessProvider | None

    def arm_for_foreground_handoff(self, *, favorite_row_target: str) -> VerifiedWindowSnapshot:
        self._validate_required_sell_targets(favorite_row_target)
        snapshot = self._find_and_verify(expected_hwnd=None, require_foreground=False)
        self.armed_hwnd = snapshot.candidate.hwnd
        self.armed_candidate = snapshot.candidate
        return snapshot

    def favorite_page_ready(self) -> bool:
        provider = self.readiness_provider
        if provider is None:
            return False
        return bool(provider.favorite_page_ready(self.verify_window()))

    def confirm_button_ready(self) -> bool:
        provider = self.readiness_provider
        if provider is None:
            return False
        return bool(provider.confirm_button_ready(self.verify_window()))

    def _validate_required_sell_targets(self, favorite_row_target: str) -> None:
        report = self.profile.validate_profile()
        findings = {(item.category, item.target_id): item for item in report.findings}
        for target_id in REQUIRED_SELL_OCR_TARGETS:
            finding = findings.get(("ocr_region", target_id))
            if finding is None or not finding.valid or finding.status != "ready":
                raise LiveBuyWorkflowError(f"Required SELL OCR target {target_id!r} is not READY.")
        for target_id in (favorite_row_target, *REQUIRED_SELL_CLICK_TARGETS):
            finding = findings.get(("click_target", target_id))
            if finding is None or not finding.valid or finding.status != "ready":
                raise LiveBuyWorkflowError(f"Required SELL click target {target_id!r} is not READY.")
