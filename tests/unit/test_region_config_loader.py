from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fc_auto.domain.errors import RegionConfigError
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.region_guard import SafeRegion


class RegionConfigLoaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.loader = RegionConfigLoader()

    def test_load_regions_from_in_memory_dictionary(self) -> None:
        regions = self.loader.load_from_dict(
            {
                "regions": {
                    "R01": {
                        "name": "favorite_list",
                        "usage": ["click_guard"],
                        "description": "Favorite table.",
                        "x": 10,
                        "y": 20,
                        "width": 100,
                        "height": 50,
                    }
                }
            }
        )

        self.assertIsInstance(regions["R01"], SafeRegion)
        self.assertEqual(regions["R01"].x, 10)
        self.assertEqual(regions["R01"].metadata["name"], "favorite_list")
        self.assertEqual(regions["R01"].metadata["usage"], ["click_guard"])

    def test_load_regions_from_temporary_yaml_file(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "regions.yaml"
            path.write_text(
                "\n".join(
                    [
                        "version: 1",
                        "regions:",
                        "  B04:",
                        "    name: quantity_input",
                        "    usage:",
                        "      - click",
                        "    x: 1",
                        "    y: 2",
                        "    width: 3",
                        "    height: 4",
                    ]
                ),
                encoding="utf-8",
            )

            regions = self.loader.load_from_path(path)

        self.assertEqual(regions["B04"].width, 3)
        self.assertEqual(regions["B04"].metadata["source_path"], str(path))

    def test_load_read_only_existing_example_config(self) -> None:
        regions = self.loader.load_from_path("configs/regions/fc_online_regions.example.yaml")

        for region_id in (
            "R01",
            "R02",
            "R03",
            "R04",
            "R05",
            "B01",
            "B02",
            "B03",
            "B04",
            "B05",
            "B06",
            "B07",
            "B08",
            "S01",
            "S02",
            "S03",
            "S04",
            "S05",
            "S06",
            "S07",
            "S08",
        ):
            self.assertIn(region_id, regions)

        self.assertEqual(regions["B02"].metadata["name"], "max_price")
        self.assertEqual(regions["B02"].metadata["screen_id"], "buy_player_window")

    def test_invalid_missing_id_is_rejected(self) -> None:
        with self.assertRaises(RegionConfigError):
            self.loader.load_from_dict(
                {
                    "regions": [
                        {
                            "name": "favorite_list",
                            "usage": ["click_guard"],
                            "x": 0,
                            "y": 0,
                            "width": 10,
                            "height": 10,
                        }
                    ]
                }
            )

    def test_invalid_missing_bounds_are_rejected(self) -> None:
        with self.assertRaisesRegex(RegionConfigError, "missing 'width'"):
            self.loader.load_from_dict(
                {
                    "regions": {
                        "R01": {
                            "name": "favorite_list",
                            "usage": ["click_guard"],
                            "x": 0,
                            "y": 0,
                            "height": 10,
                        }
                    }
                }
            )

    def test_invalid_negative_width_is_rejected(self) -> None:
        with self.assertRaisesRegex(RegionConfigError, "invalid bounds"):
            self.loader.load_from_dict(
                {
                    "regions": {
                        "R01": {
                            "name": "favorite_list",
                            "usage": ["click_guard"],
                            "x": 0,
                            "y": 0,
                            "width": -1,
                            "height": 10,
                        }
                    }
                }
            )

    def test_invalid_duplicate_id_is_rejected(self) -> None:
        with self.assertRaisesRegex(RegionConfigError, "Duplicate region id"):
            self.loader.load_from_dict(
                {
                    "regions": [
                        {
                            "id": "R01",
                            "name": "favorite_list",
                            "usage": ["click_guard"],
                            "x": 0,
                            "y": 0,
                            "width": 10,
                            "height": 10,
                        },
                        {
                            "id": "R01",
                            "name": "favorite_list_duplicate",
                            "usage": ["click_guard"],
                            "x": 20,
                            "y": 20,
                            "width": 10,
                            "height": 10,
                        },
                    ]
                }
            )

    def test_metadata_is_preserved_and_copied(self) -> None:
        config = {
            "regions": {
                "B05": {
                    "name": "buy_confirm_button",
                    "aliases": ["submit_buy"],
                    "usage": ["click", "template"],
                    "description": "Confirm BUY.",
                    "x": 10,
                    "y": 20,
                    "width": 30,
                    "height": 40,
                    "metadata": {"nested": {"value": 1}},
                }
            }
        }

        regions = self.loader.load_from_dict(config)
        config["regions"]["B05"]["metadata"]["nested"]["value"] = 2

        self.assertEqual(regions["B05"].metadata["nested"]["value"], 1)
        self.assertEqual(regions["B05"].metadata["aliases"], ["submit_buy"])

    def test_region_guard_integration_with_loaded_regions(self) -> None:
        guard = self.loader.load_guard_from_dict(
            {
                "regions": {
                    "S05": {
                        "name": "sell_confirm_button",
                        "usage": ["click"],
                        "x": 100,
                        "y": 200,
                        "width": 50,
                        "height": 25,
                    }
                }
            }
        )

        self.assertTrue(guard.check_point("S05", 120, 210, action_type="click").allowed)
        self.assertFalse(guard.check_point("S05", 200, 210, action_type="click").allowed)

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = Path("src/fc_auto/safety/region_config_loader.py").read_text(encoding="utf-8")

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
