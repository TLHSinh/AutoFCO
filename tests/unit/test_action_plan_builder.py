from __future__ import annotations

import unittest
from datetime import datetime, timezone
from pathlib import Path

from fc_auto.domain.errors import ActionPlanBuildError
from fc_auto.safety.action_plan_builder import (
    SemanticActionPlanBuilder,
    SemanticActionPlanStep,
)
from fc_auto.safety.action_region_map import ActionRegionMapping, SemanticActionRegionMapper
from fc_auto.safety.action_request_builder import SemanticActionRequestBuilder
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.region_guard import SafeRegion


EXAMPLE_CONFIG = Path("configs/regions/fc_online_regions.example.yaml")
FIXED_NOW = datetime(2026, 7, 9, 8, 30, tzinfo=timezone.utc)
BUY_SEQUENCE = (
    "favorite.select_row_1",
    "buy.open_dialog",
    "buy.read_max_price",
    "buy.cancel_order",
    "buy.open_dialog",
    "buy.read_max_price",
    "buy.price_input",
    "buy.quantity_input",
    "buy.confirm_order",
    "buy.verify_order_table_last_row",
)
SELL_SEQUENCE = (
    "favorite.select_row_1",
    "sell.open_dialog",
    "sell.read_min_price",
    "sell.cancel_order",
    "sell.open_dialog",
    "sell.read_min_price",
    "sell.price_input",
    "sell.quantity_input",
    "sell.confirm_order",
    "sell.verify_order_table_first_row",
)


class SemanticActionPlanBuilderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.regions = RegionConfigLoader().load_from_path(EXAMPLE_CONFIG)
        self.builder = SemanticActionPlanBuilder(clock=lambda: FIXED_NOW)

    def test_build_buy_plan_row_1(self) -> None:
        plan = self.builder.build_buy_plan(self.regions, favorite_row=1)

        self.assertEqual(plan.workflow_type, "BUY")
        self.assertEqual(plan.favorite_row, 1)
        self.assertEqual(plan.semantic_actions(), BUY_SEQUENCE)
        self.assertTrue(plan.dry_run)

    def test_build_buy_plan_row_2(self) -> None:
        plan = self.builder.build_buy_plan(self.regions, favorite_row=2)

        self.assertEqual(plan.steps[0].semantic_action, "favorite.select_row_2")
        self.assertEqual(plan.steps[0].request.region_id, "R03")

    def test_build_sell_plan_row_1(self) -> None:
        plan = self.builder.build_sell_plan(self.regions, favorite_row=1)

        self.assertEqual(plan.workflow_type, "SELL")
        self.assertEqual(plan.favorite_row, 1)
        self.assertEqual(plan.semantic_actions(), SELL_SEQUENCE)

    def test_build_sell_plan_row_2(self) -> None:
        plan = self.builder.build_sell_plan(self.regions, favorite_row=2)

        self.assertEqual(plan.steps[0].semantic_action, "favorite.select_row_2")
        self.assertEqual(plan.steps[0].request.region_id, "R03")

    def test_buy_sequence_order(self) -> None:
        plan = self.builder.build_buy_plan(self.regions, favorite_row=1)

        self.assertEqual(plan.semantic_actions(), BUY_SEQUENCE)

    def test_sell_sequence_order(self) -> None:
        plan = self.builder.build_sell_plan(self.regions, favorite_row=1)

        self.assertEqual(plan.semantic_actions(), SELL_SEQUENCE)

    def test_each_step_has_index_semantic_action_request_and_metadata(self) -> None:
        plan = self.builder.build_buy_plan(
            self.regions,
            favorite_row=1,
            reset_window_expression="L-40 -> C-15",
            metadata={"source": "unit"},
        )

        for expected_index, step in enumerate(plan.steps, start=1):
            self.assertIsInstance(step, SemanticActionPlanStep)
            self.assertEqual(step.index, expected_index)
            self.assertEqual(step.request.semantic_action, step.semantic_action)
            self.assertIn("step_index", step.metadata)
            self.assertEqual(step.metadata["plan_metadata"]["source"], "unit")
            self.assertEqual(step.metadata["click_source"], "semantic_region_center")
            self.assertEqual(step.metadata["template_role"], "evidence_only")
            self.assertEqual(step.metadata["ocr_role"], "future_price_data")
            self.assertEqual(step.request.metadata["click_source"], "semantic_region_center")
            self.assertEqual(step.request.metadata["template_role"], "evidence_only")

    def test_read_steps_do_not_have_click_points(self) -> None:
        plan = self.builder.build_buy_plan(self.regions, favorite_row=1)
        read_steps = [step for step in plan.steps if step.request.action_type == "ocr"]

        self.assertGreaterEqual(len(read_steps), 1)
        self.assertTrue(all(step.request.click_point is None for step in read_steps))

    def test_click_steps_have_valid_click_points(self) -> None:
        plan = self.builder.build_sell_plan(self.regions, favorite_row=2)

        for step in plan.steps:
            if step.request.action_type != "click":
                continue
            self.assertIsNotNone(step.request.click_point)
            region = self.regions[step.request.region_id]
            self.assertTrue(region.contains_point(step.request.click_point.x, step.request.click_point.y))

    def test_buy_plan_uses_official_region_first_metadata_and_regions(self) -> None:
        plan = self.builder.build_buy_plan(self.regions, favorite_row=2)
        regions_by_action = {step.semantic_action: step.request.region_id for step in plan.steps}

        self.assertEqual(plan.metadata["user_precondition"], "favorite_page_already_open")
        self.assertEqual(plan.metadata["click_source"], "semantic_region_center")
        self.assertEqual(plan.metadata["template_role"], "evidence_only")
        self.assertEqual(plan.metadata["ocr_role"], "future_price_data")
        self.assertEqual(plan.metadata["price_tracking"]["last_price_label"], "LastMaxPrice")
        self.assertEqual(plan.metadata["price_tracking"]["current_price_label"], "CurrentMaxPrice")
        self.assertEqual(
            plan.metadata["success_verification"]["condition"],
            "price == CurrentMaxPrice and quantity < 5",
        )
        self.assertEqual(regions_by_action["favorite.select_row_2"], "R03")
        self.assertEqual(regions_by_action["buy.open_dialog"], "R04")
        self.assertEqual(regions_by_action["buy.read_max_price"], "B02")
        self.assertEqual(regions_by_action["buy.cancel_order"], "B06")
        self.assertEqual(regions_by_action["buy.confirm_order"], "B05")
        self.assertEqual(regions_by_action["buy.verify_order_table_last_row"], "B08")

    def test_sell_plan_uses_official_region_first_metadata_and_regions(self) -> None:
        plan = self.builder.build_sell_plan(self.regions, favorite_row=1)
        regions_by_action = {step.semantic_action: step.request.region_id for step in plan.steps}

        self.assertEqual(plan.metadata["user_precondition"], "favorite_page_already_open")
        self.assertEqual(plan.metadata["click_source"], "semantic_region_center")
        self.assertEqual(plan.metadata["template_role"], "evidence_only")
        self.assertEqual(plan.metadata["ocr_role"], "future_price_data")
        self.assertEqual(plan.metadata["price_tracking"]["last_price_label"], "LastMinPrice")
        self.assertEqual(plan.metadata["price_tracking"]["current_price_label"], "CurrentMinPrice")
        self.assertEqual(
            plan.metadata["success_verification"]["condition"],
            "price == CurrentMinPrice and quantity < 3",
        )
        self.assertEqual(regions_by_action["favorite.select_row_1"], "R02")
        self.assertEqual(regions_by_action["sell.open_dialog"], "R05")
        self.assertEqual(regions_by_action["sell.read_min_price"], "S02")
        self.assertEqual(regions_by_action["sell.cancel_order"], "S06")
        self.assertEqual(regions_by_action["sell.confirm_order"], "S05")
        self.assertEqual(regions_by_action["sell.verify_order_table_first_row"], "S08")

    def test_unknown_workflow_type_raises_clear_error(self) -> None:
        with self.assertRaisesRegex(ActionPlanBuildError, "Unknown workflow type"):
            self.builder.build_plan("HOLD", self.regions, favorite_row=1)

    def test_unsupported_favorite_row_raises_clear_error(self) -> None:
        with self.assertRaisesRegex(ActionPlanBuildError, "favorite.select_row_3"):
            self.builder.build_buy_plan(self.regions, favorite_row=3)

    def test_missing_mapped_region_raises_clear_error(self) -> None:
        mapper = SemanticActionRegionMapper(
            [
                ActionRegionMapping(
                    action="favorite.select_row_1",
                    region_id="R02",
                    action_type="click",
                ),
                ActionRegionMapping(
                    action="buy.open_dialog",
                    region_id="MISSING",
                    action_type="click",
                ),
            ]
        )
        builder = SemanticActionPlanBuilder(
            request_builder=SemanticActionRequestBuilder(mapper=mapper),
            clock=lambda: FIXED_NOW,
        )

        with self.assertRaisesRegex(ActionPlanBuildError, "not loaded"):
            builder.build_buy_plan(self.regions, favorite_row=1)

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"nested": {"value": 1}}

        plan = self.builder.build_sell_plan(self.regions, favorite_row=1, metadata=metadata)
        plan.metadata["nested"]["value"] = 2
        plan_dict = plan.to_dict()
        plan_dict["metadata"]["nested"]["value"] = 3

        self.assertEqual(metadata, {"nested": {"value": 1}})

    def test_plan_serialization_to_dict(self) -> None:
        plan = self.builder.build_buy_plan(
            self.regions,
            favorite_row=1,
            reset_window_expression="L-40 -> C-15",
            metadata={"profile": "mock"},
        )
        data = plan.to_dict()

        self.assertEqual(data["workflow_type"], "BUY")
        self.assertEqual(data["favorite_row"], 1)
        self.assertEqual(data["reset_window_expression"], "L-40 -> C-15")
        self.assertEqual(data["created_at"], FIXED_NOW.isoformat())
        self.assertEqual(data["steps"][0]["semantic_action"], "favorite.select_row_1")
        self.assertEqual(data["steps"][0]["request"]["region_id"], "R02")
        self.assertEqual(data["metadata"]["profile"], "mock")
        self.assertEqual(data["metadata"]["user_precondition"], "favorite_page_already_open")
        self.assertEqual(data["metadata"]["click_source"], "semantic_region_center")
        self.assertEqual(data["metadata"]["template_role"], "evidence_only")

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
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
