from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import unittest

from fc_auto.window.fixed_coordinate_profile import FixedCoordinateProfile


ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = ROOT / "scripts/generate_scaled_fixed_profile.py"
SOURCE_PROFILE = ROOT / "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json"
DERIVED_PROFILE = ROOT / "configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json"


def load_script():
    spec = importlib.util.spec_from_file_location("generate_scaled_fixed_profile", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GenerateScaledFixedProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.script = load_script()

    def test_generate_scaled_profile_creates_1600x900_profile_from_1920x1080(self) -> None:
        data = self.script.generate_scaled_profile(
            source_profile=SOURCE_PROFILE,
            target_client_width=1600,
            target_client_height=900,
        )
        self.assertEqual(data["client_width"], 1600)
        self.assertEqual(data["client_height"], 900)
        self.assertEqual(data["profile_id"], "fc_online_1600x900_physical_laptop_scale125_derived")
        self.assertEqual(data["metadata"]["status"], "unvalidated")
        self.assertEqual(data["metadata"]["scale_x"], 1600 / 1920)
        self.assertEqual(data["metadata"]["scale_y"], 900 / 1080)
        self.assertFalse(data["metadata"]["runtime_scaling_allowed"])

    def test_generated_profile_contains_expected_scaled_examples(self) -> None:
        data = json.loads(DERIVED_PROFILE.read_text(encoding="utf-8"))
        self.assertEqual(data["click_targets"]["favorite.player_row_03"], {"click_x": 396, "click_y": 346})
        self.assertEqual(
            data["regions"]["favorite.buy_open_button"],
            {"x": 1013, "y": 783, "width": 167, "height": 35, "expected_text": "Mua cau thu"},
        )
        self.assertEqual(data["click_targets"]["favorite.buy_open_button"]["click_x"], 1100)
        self.assertEqual(data["regions"]["buy.max_price"], {
            "x": 1125,
            "y": 360,
            "width": 167,
            "height": 30,
            "preprocess_hint": "grayscale_scale_2x",
        })
        self.assertEqual(data["click_targets"]["buy.max_price_click"], {"click_x": 1250, "click_y": 375})
        self.assertEqual(data["regions"]["buy.order_table_last_row"]["y"], 442)
        self.assertEqual(data["regions"]["buy.order_table_last_row"]["height"], 25)

    def test_generated_click_targets_stay_inside_declared_bboxes(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(DERIVED_PROFILE)
        report = profile.validate_profile()
        click_findings = [item for item in report.findings if item.category == "click_target"]
        self.assertTrue(all(item.valid for item in click_findings))
        self.assertEqual(
            next(item for item in click_findings if item.target_id == "buy.confirm_button").status,
            "ready",
        )

    def test_generated_regions_stay_inside_client_bounds(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(DERIVED_PROFILE)
        self.assertEqual((profile.reference_client_width, profile.reference_client_height), (1600, 900))
        profile.validate_fixed_client_profile(expected_width=1600, expected_height=900)
        self.assertTrue(profile.validate_profile().ocr_regions_ready)

    def test_visible_row_count_is_not_scaled(self) -> None:
        data = json.loads(DERIVED_PROFILE.read_text(encoding="utf-8"))
        self.assertEqual(data["regions"]["favorite.player_rows_area"]["visible_row_count"], 14)
        self.assertEqual(data["table_contracts"]["favorite.player_rows_area"]["visible_row_count"], 14)

    def test_text_status_and_note_fields_are_preserved(self) -> None:
        data = json.loads(DERIVED_PROFILE.read_text(encoding="utf-8"))
        self.assertEqual(data["regions"]["favorite.buy_open_button"]["expected_text"], "Mua cau thu")
        self.assertEqual(data["click_targets"]["buy.confirm_button"]["status"], "ready")
        self.assertIn("Corrected click point", data["click_targets"]["buy.confirm_button"]["note"])
        self.assertEqual(data["table_contracts"]["buy.order_table"]["status"], "disabled")


if __name__ == "__main__":
    unittest.main()
