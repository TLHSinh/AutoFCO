import re
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REGION_CONFIG = PROJECT_ROOT / "configs" / "regions" / "fc_online_regions.example.yaml"
SCREEN_REFERENCE = PROJECT_ROOT / "docs" / "09_screen_reference.md"

REQUIRED_REGION_NAMES = {
    "favorite_list",
    "player_row_area",
    "buy_button",
    "sell_button",
    "cancel_button",
    "buy_window",
    "sell_window",
    "max_price",
    "min_price",
    "price_input",
    "order_table",
    "success_popup",
    "error_popup",
}


class RequiredRegionNameTests(unittest.TestCase):
    def test_shared_required_region_names_are_declared(self) -> None:
        text = REGION_CONFIG.read_text(encoding="utf-8")
        shared_block = text.split("shared_required_region_names:", 1)[1].split("pending_regions:", 1)[0]
        declared_names = set(re.findall(r"  - ([a-z0-9_]+)", shared_block))

        self.assertEqual(REQUIRED_REGION_NAMES, declared_names)

    def test_required_region_names_are_documented(self) -> None:
        text = SCREEN_REFERENCE.read_text(encoding="utf-8")

        for region_name in REQUIRED_REGION_NAMES:
            with self.subTest(region=region_name):
                self.assertIn(f"`{region_name}`", text)

    def test_region_config_uses_canonical_names_not_old_names(self) -> None:
        text = REGION_CONFIG.read_text(encoding="utf-8")

        self.assertIn("name: favorite_list", text)
        self.assertIn("name: player_row_area", text)
        self.assertIn("name: max_price", text)
        self.assertIn("name: min_price", text)
        self.assertNotIn('name: "favorite_list_area"', text)
        self.assertNotIn('name: "max_price_region"', text)
        self.assertNotIn('name: "min_price_region"', text)

    def test_workflow_critical_buy_and_sell_regions_exist(self) -> None:
        text = REGION_CONFIG.read_text(encoding="utf-8")

        for region_name in (
            "buy_window",
            "sell_window",
            "max_price",
            "min_price",
            "buy_confirm_button",
            "sell_confirm_button",
            "buy_order_table_last_row",
            "sell_order_table_first_row",
        ):
            with self.subTest(region=region_name):
                self.assertRegex(text, rf"\n        name: {region_name}\n")

    def test_popup_regions_remain_pending_until_annotated(self) -> None:
        text = REGION_CONFIG.read_text(encoding="utf-8")

        self.assertNotRegex(text, r"\n        name: success_popup\n")
        self.assertNotRegex(text, r"\n        name: error_popup\n")
        self.assertIn("success_popup:", text)
        self.assertIn("error_popup:", text)


if __name__ == "__main__":
    unittest.main()
