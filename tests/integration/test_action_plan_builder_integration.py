from __future__ import annotations

import unittest
from pathlib import Path

from fc_auto.safety.action_plan_builder import SemanticActionPlanBuilder
from fc_auto.safety.action_region_map import SemanticActionRegionMapper
from fc_auto.safety.action_request_builder import SemanticActionRequestBuilder
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.region_guard import RegionGuard


EXAMPLE_CONFIG = Path("configs/regions/fc_online_regions.example.yaml")


class SemanticActionPlanBuilderIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.regions = RegionConfigLoader().load_from_path(EXAMPLE_CONFIG)
        self.region_guard = RegionGuard(self.regions)
        self.mapper = SemanticActionRegionMapper.default()
        self.request_builder = SemanticActionRequestBuilder(mapper=self.mapper)
        self.plan_builder = SemanticActionPlanBuilder(request_builder=self.request_builder)

    def test_build_buy_and_sell_plans_from_example_config(self) -> None:
        self.mapper.validate_regions(self.region_guard)

        buy_plan = self.plan_builder.build_buy_plan(self.region_guard, favorite_row=1)
        sell_plan = self.plan_builder.build_sell_plan(self.region_guard, favorite_row=2)

        self.assertEqual(buy_plan.workflow_type, "BUY")
        self.assertEqual(sell_plan.workflow_type, "SELL")
        self.assertEqual(buy_plan.steps[0].request.region_id, "R02")
        self.assertEqual(sell_plan.steps[0].request.region_id, "R03")
        self.assertEqual(buy_plan.steps[-1].semantic_action, "buy.verify_order_table_last_row")
        self.assertEqual(sell_plan.steps[-1].semantic_action, "sell.verify_order_table_first_row")
        self.assertEqual(buy_plan.metadata["click_source"], "semantic_region_center")
        self.assertEqual(sell_plan.metadata["template_role"], "evidence_only")
        self.assertEqual(
            buy_plan.metadata["success_verification"]["condition"],
            "price == CurrentMaxPrice and quantity < 5",
        )
        self.assertEqual(
            sell_plan.metadata["success_verification"]["condition"],
            "price == CurrentMinPrice and quantity < 3",
        )

    def test_region_guard_validates_all_click_steps(self) -> None:
        plan = self.plan_builder.build_buy_plan(self.region_guard, favorite_row=1)

        for step in plan.steps:
            request = step.request
            if request.action_type != "click":
                continue
            decision = self.region_guard.check_point(
                request.region_id,
                request.click_point.x,
                request.click_point.y,
                action_type=request.action_type,
                metadata={"semantic_action": request.semantic_action},
            )
            self.assertTrue(decision.allowed, step.semantic_action)

    def test_non_click_steps_are_trace_only_requests(self) -> None:
        plan = self.plan_builder.build_sell_plan(self.region_guard, favorite_row=2)
        read_steps = [step for step in plan.steps if step.request.action_type == "ocr"]

        self.assertGreaterEqual(len(read_steps), 1)
        for step in read_steps:
            self.assertIsNone(step.request.click_point)
            self.assertIn("request", step.to_dict())

    def test_source_safety_has_no_execution_or_capture_dependencies(self) -> None:
        source = Path("src/fc_auto/safety/action_plan_builder.py").read_text(encoding="utf-8")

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
            "ScreenCapture",
            "TemplateMatcher",
            "PopupDetector",
        )
        for token in forbidden:
            self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
