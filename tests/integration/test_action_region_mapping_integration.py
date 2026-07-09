from pathlib import Path
import unittest

from fc_auto.safety.action_region_map import SemanticActionRegionMapper
from fc_auto.safety.click_permission import ClickActionRequest, ClickPermission
from fc_auto.safety.focus_guard import FocusGuard
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.safety_policy import SafetyDecisionCode, SafetyPolicy


class FakeFocusProvider:
    def is_focused(self, expected_target: str | None = None) -> bool:
        return True


class ActionRegionMappingIntegrationTests(unittest.TestCase):
    def test_loader_mapper_guard_and_click_permission_work_together(self) -> None:
        loader = RegionConfigLoader()
        mapper = SemanticActionRegionMapper.default()
        guard = loader.load_guard_from_path("configs/regions/fc_online_regions.example.yaml")

        region_id = mapper.resolve_region_id("buy.confirm_order")
        region = mapper.resolve_region("buy.confirm_order", guard)
        guard_decision = guard.check_point(region_id, 1235, 876, action_type="click")
        permission = ClickPermission(
            safety_policy=SafetyPolicy(),
            focus_guard=FocusGuard(provider=FakeFocusProvider()),
            region_guard=guard,
        )
        permission_decision = permission.evaluate(
            ClickActionRequest(
                action_type="click",
                region_id=region_id,
                x=1235,
                y=876,
                workflow_state="RUNNING",
                safety_state="RUNNING",
                metadata={"semantic_action": "buy.confirm_order"},
            )
        )

        self.assertEqual(region_id, "B05")
        self.assertEqual(region.region_id, "B05")
        self.assertTrue(guard_decision.allowed)
        self.assertTrue(permission_decision.allowed)
        self.assertEqual(permission_decision.reason_code, SafetyDecisionCode.ALLOWED.value)

    def test_mapper_validates_default_mapping_against_example_regions(self) -> None:
        regions = RegionConfigLoader().load_from_path("configs/regions/fc_online_regions.example.yaml")

        SemanticActionRegionMapper.default().validate_regions(regions)

    def test_sell_confirm_order_resolves_and_blocks_outside_point(self) -> None:
        guard = RegionConfigLoader().load_guard_from_path(
            "configs/regions/fc_online_regions.example.yaml"
        )
        mapper = SemanticActionRegionMapper.default()
        region_id = mapper.resolve_region_id("sell.confirm_order")
        permission = ClickPermission(
            safety_policy=SafetyPolicy(),
            focus_guard=FocusGuard(provider=FakeFocusProvider()),
            region_guard=guard,
        )

        decision = permission.evaluate(
            ClickActionRequest(
                action_type="click",
                region_id=region_id,
                x=10,
                y=10,
                workflow_state="RUNNING",
                safety_state="RUNNING",
            )
        )

        self.assertEqual(region_id, "S05")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.POINT_OUTSIDE_REGION.value)

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = Path("src/fc_auto/safety/action_region_map.py").read_text(encoding="utf-8")

        for forbidden in (
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "cv2",
            "ReadProcessMemory",
            "CreateRemoteThread",
        ):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
