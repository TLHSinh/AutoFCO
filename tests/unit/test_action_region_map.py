from pathlib import Path
import unittest

from fc_auto.domain.errors import ActionRegionMapError
from fc_auto.safety.action_region_map import (
    ActionRegionMapping,
    SemanticActionRegionMapper,
)
from fc_auto.safety.region_config_loader import RegionConfigLoader


class SemanticActionRegionMapperTests(unittest.TestCase):
    def test_default_mapping_includes_favorite_buy_and_sell_actions(self) -> None:
        mapper = SemanticActionRegionMapper.default()

        self.assertIn("favorite.select_row_1", mapper.mappings)
        self.assertIn("buy.confirm_order", mapper.mappings)
        self.assertIn("sell.confirm_order", mapper.mappings)

    def test_resolve_favorite_select_row_2(self) -> None:
        self.assertEqual(
            SemanticActionRegionMapper.default().resolve_region_id("favorite.select_row_2"),
            "R03",
        )

    def test_resolve_buy_open_dialog(self) -> None:
        self.assertEqual(
            SemanticActionRegionMapper.default().resolve_region_id("buy.open_dialog"),
            "R04",
        )

    def test_resolve_buy_confirm_order(self) -> None:
        self.assertEqual(
            SemanticActionRegionMapper.default().resolve_region_id("buy.confirm_order"),
            "B05",
        )

    def test_resolve_sell_confirm_order(self) -> None:
        self.assertEqual(
            SemanticActionRegionMapper.default().resolve_region_id("sell.confirm_order"),
            "S05",
        )

    def test_resolve_buy_read_max_price(self) -> None:
        self.assertEqual(
            SemanticActionRegionMapper.default().resolve_region_id("buy.read_max_price"),
            "B02",
        )

    def test_resolve_sell_read_min_price(self) -> None:
        self.assertEqual(
            SemanticActionRegionMapper.default().resolve_region_id("sell.read_min_price"),
            "S02",
        )

    def test_unknown_semantic_action_raises_clear_error(self) -> None:
        with self.assertRaisesRegex(ActionRegionMapError, "Unknown semantic action"):
            SemanticActionRegionMapper.default().resolve_region_id("buy.teleport")

    def test_mapped_region_id_missing_from_loaded_regions_raises_clear_error(self) -> None:
        mapper = SemanticActionRegionMapper({"buy.confirm_order": "B05"})

        with self.assertRaisesRegex(ActionRegionMapError, "not loaded"):
            mapper.resolve_region("buy.confirm_order", {})

    def test_invalid_mapping_definition_raises_clear_error(self) -> None:
        with self.assertRaises(ActionRegionMapError):
            SemanticActionRegionMapper([{"action": "", "region_id": "B05"}])

        with self.assertRaises(ActionRegionMapError):
            SemanticActionRegionMapper([{"action": "buy.confirm_order"}])

    def test_duplicate_semantic_action_mapping_raises_clear_error(self) -> None:
        with self.assertRaisesRegex(ActionRegionMapError, "Duplicate semantic action"):
            SemanticActionRegionMapper(
                [
                    {"action": "buy.confirm_order", "region_id": "B05"},
                    {"action": "buy.confirm_order", "region_id": "B06"},
                ]
            )

    def test_mapping_preserves_metadata(self) -> None:
        mapper = SemanticActionRegionMapper(
            [
                {
                    "action": "buy.confirm_order",
                    "region_id": "B05",
                    "action_type": "click",
                    "workflow_type": "BUY",
                    "description": "Confirm BUY.",
                    "expected_usage": ["click", "template", "click"],
                    "metadata": {"nested": {"value": 1}},
                }
            ]
        )

        mapping = mapper.get_mapping("buy.confirm_order")

        self.assertEqual(mapping.action_type, "click")
        self.assertEqual(mapping.workflow_type, "BUY")
        self.assertEqual(mapping.expected_usage, ("click", "template"))
        self.assertEqual(mapping.metadata["nested"]["value"], 1)

    def test_resolve_to_safe_region_using_loaded_config(self) -> None:
        regions = RegionConfigLoader().load_from_path("configs/regions/fc_online_regions.example.yaml")

        region = SemanticActionRegionMapper.default().resolve_region("buy.confirm_order", regions)

        self.assertEqual(region.region_id, "B05")
        self.assertEqual(region.metadata["name"], "buy_confirm_button")

    def test_validate_regions_rejects_unloaded_mapped_region(self) -> None:
        mapper = SemanticActionRegionMapper({"buy.confirm_order": "B05"})

        with self.assertRaisesRegex(ActionRegionMapError, "Mapped region IDs are not loaded"):
            mapper.validate_regions({})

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

    def test_action_region_mapping_serializes_to_dict(self) -> None:
        mapping = ActionRegionMapping(
            action="sell.confirm_order",
            region_id="S05",
            action_type="click",
            workflow_type="SELL",
        )

        data = mapping.to_dict()

        self.assertEqual(data["action"], "sell.confirm_order")
        self.assertEqual(data["region_id"], "S05")


if __name__ == "__main__":
    unittest.main()
