from __future__ import annotations

import unittest
from pathlib import Path

from fc_auto.domain.errors import ActionRequestBuildError
from fc_auto.safety.action_region_map import (
    ActionRegionMapping,
    SemanticActionRegionMapper,
)
from fc_auto.safety.action_request_builder import SemanticActionRequestBuilder
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.region_guard import SafeRegion


EXAMPLE_CONFIG = Path("configs/regions/fc_online_regions.example.yaml")


class SemanticActionRequestBuilderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.regions = RegionConfigLoader().load_from_path(EXAMPLE_CONFIG)
        self.builder = SemanticActionRequestBuilder()

    def test_build_request_for_favorite_select_row_2(self) -> None:
        request = self.builder.build("favorite.select_row_2", self.regions)

        self.assertEqual(request.semantic_action, "favorite.select_row_2")
        self.assertEqual(request.action_type, "click")
        self.assertEqual(request.region_id, "R03")
        self.assertEqual(request.region_name, "player_row_2_reference")
        self.assertEqual(request.click_point.to_dict(), {"x": 539, "y": 353})
        self.assertTrue(request.dry_run)

    def test_build_request_for_buy_open_dialog(self) -> None:
        request = self.builder.build("buy.open_dialog", self.regions)

        self.assertEqual(request.workflow_type, "BUY")
        self.assertEqual(request.region_id, "R04")
        self.assertEqual(request.click_point.to_dict(), {"x": 1315, "y": 999})

    def test_build_request_for_buy_confirm_order(self) -> None:
        request = self.builder.build("buy.confirm_order", self.regions)

        self.assertEqual(request.workflow_type, "BUY")
        self.assertEqual(request.region_id, "B05")
        self.assertEqual(request.bounds.to_dict(), {"x": 1134, "y": 854, "width": 201, "height": 44})
        self.assertEqual(request.click_point.to_dict(), {"x": 1235, "y": 876})

    def test_build_request_for_sell_confirm_order(self) -> None:
        request = self.builder.build("sell.confirm_order", self.regions)

        self.assertEqual(request.workflow_type, "SELL")
        self.assertEqual(request.region_id, "S05")
        self.assertEqual(request.click_point.to_dict(), {"x": 1238, "y": 919})

    def test_build_read_request_for_buy_read_max_price(self) -> None:
        request = self.builder.build("buy.read_max_price", self.regions)

        self.assertEqual(request.action_type, "ocr")
        self.assertEqual(request.region_id, "B02")
        self.assertIsNone(request.click_point)

    def test_build_read_request_for_sell_read_min_price(self) -> None:
        request = self.builder.build("sell.read_min_price", self.regions)

        self.assertEqual(request.action_type, "ocr")
        self.assertEqual(request.region_id, "S02")
        self.assertIsNone(request.click_point)

    def test_click_point_from_mapping_metadata_is_used_when_valid(self) -> None:
        mapper = SemanticActionRegionMapper(
            [
                ActionRegionMapping(
                    action="custom.click",
                    region_id="A01",
                    action_type="click",
                    metadata={"click_point": {"x": 4, "y": 5}},
                )
            ]
        )
        region = SafeRegion(region_id="A01", x=0, y=0, width=10, height=10)

        request = SemanticActionRequestBuilder(mapper=mapper).build(
            "custom.click",
            {"A01": region},
        )

        self.assertEqual(request.click_point.to_dict(), {"x": 4, "y": 5})

    def test_center_point_fallback_works_for_click_region_without_point(self) -> None:
        mapper = SemanticActionRegionMapper(
            [
                ActionRegionMapping(
                    action="custom.click",
                    region_id="A01",
                    action_type="click",
                )
            ]
        )
        region = SafeRegion(region_id="A01", x=10, y=20, width=40, height=20)

        request = SemanticActionRequestBuilder(mapper=mapper).build(
            "custom.click",
            {"A01": region},
        )

        self.assertEqual(request.click_point.to_dict(), {"x": 30, "y": 30})

    def test_click_point_outside_region_raises_clear_error(self) -> None:
        mapper = SemanticActionRegionMapper(
            [
                ActionRegionMapping(
                    action="custom.click",
                    region_id="A01",
                    action_type="click",
                    metadata={"click_point": {"x": 99, "y": 99}},
                )
            ]
        )
        region = SafeRegion(region_id="A01", x=0, y=0, width=10, height=10)

        with self.assertRaisesRegex(ActionRequestBuildError, "outside region"):
            SemanticActionRequestBuilder(mapper=mapper).build("custom.click", {"A01": region})

    def test_unknown_semantic_action_raises_clear_error(self) -> None:
        with self.assertRaisesRegex(ActionRequestBuildError, "Unknown semantic action"):
            self.builder.build("unknown.action", self.regions)

    def test_unloaded_region_raises_clear_error(self) -> None:
        mapper = SemanticActionRegionMapper(
            [
                ActionRegionMapping(
                    action="custom.click",
                    region_id="MISSING",
                    action_type="click",
                )
            ]
        )

        with self.assertRaisesRegex(ActionRequestBuildError, "not loaded"):
            SemanticActionRequestBuilder(mapper=mapper).build("custom.click", self.regions)

    def test_unsupported_action_type_raises_clear_error(self) -> None:
        mapper = SemanticActionRegionMapper(
            [
                ActionRegionMapping(
                    action="custom.drag",
                    region_id="A01",
                    action_type="drag",
                )
            ]
        )
        region = SafeRegion(region_id="A01", x=0, y=0, width=10, height=10)

        with self.assertRaisesRegex(ActionRequestBuildError, "Unsupported semantic action type"):
            SemanticActionRequestBuilder(mapper=mapper).build("custom.drag", {"A01": region})

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"nested": {"value": 1}}

        request = self.builder.build("buy.confirm_order", self.regions, metadata=metadata)
        request.metadata["nested"]["value"] = 2
        request_dict = request.to_dict()
        request_dict["metadata"]["nested"]["value"] = 3

        self.assertEqual(metadata, {"nested": {"value": 1}})

    def test_request_to_dict_is_stable(self) -> None:
        request = self.builder.build("buy.confirm_order", self.regions)

        self.assertEqual(
            {
                "semantic_action": request.to_dict()["semantic_action"],
                "action_type": request.to_dict()["action_type"],
                "workflow_type": request.to_dict()["workflow_type"],
                "region_id": request.to_dict()["region_id"],
                "region_name": request.to_dict()["region_name"],
                "bounds": request.to_dict()["bounds"],
                "click_point": request.to_dict()["click_point"],
                "dry_run": request.to_dict()["dry_run"],
            },
            {
                "semantic_action": "buy.confirm_order",
                "action_type": "click",
                "workflow_type": "BUY",
                "region_id": "B05",
                "region_name": "buy_confirm_button",
                "bounds": {"x": 1134, "y": 854, "width": 201, "height": 44},
                "click_point": {"x": 1235, "y": 876},
                "dry_run": True,
            },
        )

    def test_source_has_no_real_automation_or_ocr_dependencies(self) -> None:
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
        )
        for token in forbidden:
            self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
