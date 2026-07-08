import json
import re
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REGION_CONFIG = PROJECT_ROOT / "configs" / "regions" / "fc_online_regions.example.yaml"
SCREEN_MANIFEST = PROJECT_ROOT / "configs" / "regions" / "screen_manifest.yaml"
REGION_SCHEMA = PROJECT_ROOT / "src" / "fc_auto" / "config" / "schemas" / "regions.schema.json"


class RegionManifestTests(unittest.TestCase):
    def test_region_schema_is_valid_json(self) -> None:
        schema = json.loads(REGION_SCHEMA.read_text(encoding="utf-8"))

        self.assertEqual(schema["title"], "FC Auto Region Configuration")
        self.assertIn("screens", schema["required"])
        self.assertIn("region", schema["$defs"])

    def test_manifest_references_existing_screenshots(self) -> None:
        text = SCREEN_MANIFEST.read_text(encoding="utf-8")
        screenshot_paths = re.findall(r"(?:reference_screenshot|annotated_screenshot):\s*(\S+)", text)

        self.assertEqual(len(screenshot_paths), 6)
        for relative_path in screenshot_paths:
            with self.subTest(path=relative_path):
                self.assertTrue((PROJECT_ROOT / relative_path).is_file())

    def test_manifest_covers_required_screens(self) -> None:
        text = SCREEN_MANIFEST.read_text(encoding="utf-8")

        for screen_name in ("favorite_players_page", "buy_player_window", "sell_player_window"):
            with self.subTest(screen=screen_name):
                self.assertIn(f"  {screen_name}:", text)

    def test_region_config_has_single_canonical_root(self) -> None:
        text = REGION_CONFIG.read_text(encoding="utf-8")

        self.assertEqual(len(re.findall(r"^version:", text, flags=re.MULTILINE)), 1)
        self.assertEqual(len(re.findall(r"^profile:", text, flags=re.MULTILINE)), 1)
        self.assertEqual(len(re.findall(r"^screens:", text, flags=re.MULTILINE)), 1)

    def test_each_region_declares_usage_and_bounds(self) -> None:
        text = REGION_CONFIG.read_text(encoding="utf-8")
        region_blocks = re.split(r"(?=^      [RBS]\d{2}:\n)", text, flags=re.MULTILINE)[1:]

        self.assertGreaterEqual(len(region_blocks), 20)
        for block in region_blocks:
            code = block.split(":", 1)[0].strip()
            with self.subTest(region=code):
                self.assertRegex(block, r"\n        name: \S+")
                self.assertIn("\n        usage:", block)
                self.assertRegex(block, r"\n        description: .+")
                self.assertRegex(block, r"\n        x: \d+")
                self.assertRegex(block, r"\n        y: \d+")
                self.assertRegex(block, r"\n        width: \d+")
                self.assertRegex(block, r"\n        height: \d+")

    def test_region_config_declares_pending_popup_regions(self) -> None:
        text = REGION_CONFIG.read_text(encoding="utf-8")

        self.assertIn("pending_regions:", text)
        self.assertIn("  success_popup:", text)
        self.assertIn("  error_popup:", text)


if __name__ == "__main__":
    unittest.main()
