from __future__ import annotations

import unittest
from pathlib import Path

from fc_auto.safety.action_region_map import SemanticActionRegionMapper
from fc_auto.safety.action_request_builder import SemanticActionRequestBuilder
from fc_auto.safety.click_permission import ClickActionRequest, ClickPermission
from fc_auto.safety.focus_guard import FocusGuard
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.region_guard import RegionGuard
from fc_auto.safety.safety_policy import SafetyPolicy


EXAMPLE_CONFIG = Path("configs/regions/fc_online_regions.example.yaml")


class _FocusedProvider:
    def is_focused(self, expected_target: str | None = None) -> bool:
        return True


class ActionRequestBuilderIntegrationTests(unittest.TestCase):
    def test_builder_creates_guardable_buy_confirm_order_request_without_execution(self) -> None:
        regions = RegionConfigLoader().load_from_path(EXAMPLE_CONFIG)
        region_guard = RegionGuard(regions)
        mapper = SemanticActionRegionMapper.default()
        request = SemanticActionRequestBuilder(mapper=mapper).build(
            "buy.confirm_order",
            region_guard,
        )

        self.assertEqual(request.region_id, "B05")
        self.assertEqual(request.click_point.to_dict(), {"x": 1235, "y": 876})
        self.assertTrue(
            region_guard.check_point(
                request.region_id,
                request.click_point.x,
                request.click_point.y,
                action_type=request.action_type,
            ).allowed
        )

    def test_builder_read_request_uses_region_but_no_click_point(self) -> None:
        regions = RegionConfigLoader().load_from_path(EXAMPLE_CONFIG)
        request = SemanticActionRequestBuilder().build("buy.read_max_price", regions)

        self.assertEqual(request.action_type, "ocr")
        self.assertEqual(request.region_id, "B02")
        self.assertIsNone(request.click_point)

    def test_builder_request_can_feed_click_permission_in_dry_run_path(self) -> None:
        regions = RegionConfigLoader().load_from_path(EXAMPLE_CONFIG)
        region_guard = RegionGuard(regions)
        request = SemanticActionRequestBuilder().build("buy.confirm_order", region_guard)

        permission = ClickPermission(
            safety_policy=SafetyPolicy(),
            focus_guard=FocusGuard(provider=_FocusedProvider()),
            region_guard=region_guard,
        )
        decision = permission.evaluate(
            ClickActionRequest(
                action_type=request.action_type,
                region_id=request.region_id,
                x=request.click_point.x,
                y=request.click_point.y,
                workflow_state="RUNNING",
                safety_state="RUNNING",
                metadata={"semantic_request": request.to_dict()},
            )
        )

        self.assertTrue(decision.allowed)
        self.assertEqual(decision.region_id, "B05")

    def test_source_has_no_real_execution_or_capture_dependencies(self) -> None:
        source = Path("src/fc_auto/safety/action_request_builder.py").read_text(encoding="utf-8")

        forbidden = (
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "cv2",
            "ActionExecutor",
            "MouseController",
            "KeyboardController",
            "Template",
            "Popup",
        )
        for token in forbidden:
            self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
