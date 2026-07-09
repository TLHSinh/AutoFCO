from pathlib import Path
import unittest

from fc_auto.safety.click_permission import ClickActionRequest, ClickPermission
from fc_auto.safety.focus_guard import FocusGuard
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.safety_policy import SafetyDecisionCode, SafetyPolicy


class FakeFocusProvider:
    def __init__(self, focused: bool = True) -> None:
        self.focused = focused

    def is_focused(self, expected_target: str | None = None) -> bool:
        return self.focused


class RegionConfigToSafetyIntegrationTests(unittest.TestCase):
    def test_existing_region_config_loads_into_region_guard(self) -> None:
        guard = RegionConfigLoader().load_guard_from_path(
            "configs/regions/fc_online_regions.example.yaml"
        )

        self.assertTrue(guard.has_region("R04"))
        self.assertTrue(guard.check_point("R04", 1315, 999, action_type="click").allowed)

    def test_click_permission_allows_loaded_safe_region(self) -> None:
        guard = RegionConfigLoader().load_guard_from_path(
            "configs/regions/fc_online_regions.example.yaml"
        )
        permission = ClickPermission(
            safety_policy=SafetyPolicy(),
            focus_guard=FocusGuard(provider=FakeFocusProvider(True)),
            region_guard=guard,
        )

        decision = permission.evaluate(
            ClickActionRequest(
                action_type="click",
                region_id="B05",
                x=1235,
                y=876,
                workflow_state="RUNNING",
                safety_state="RUNNING",
                metadata={"source": "integration_test"},
            )
        )

        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.ALLOWED.value)

    def test_click_permission_blocks_loaded_region_outside_point(self) -> None:
        guard = RegionConfigLoader().load_guard_from_path(
            "configs/regions/fc_online_regions.example.yaml"
        )
        permission = ClickPermission(
            safety_policy=SafetyPolicy(),
            focus_guard=FocusGuard(provider=FakeFocusProvider(True)),
            region_guard=guard,
        )

        decision = permission.evaluate(
            ClickActionRequest(
                action_type="click",
                region_id="B05",
                x=10,
                y=10,
                workflow_state="RUNNING",
                safety_state="RUNNING",
            )
        )

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, SafetyDecisionCode.POINT_OUTSIDE_REGION.value)

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        sources = [
            Path("src/fc_auto/safety/region_config_loader.py"),
            Path("src/fc_auto/safety/region_guard.py"),
            Path("src/fc_auto/safety/click_permission.py"),
        ]

        for source_path in sources:
            source = source_path.read_text(encoding="utf-8")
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
