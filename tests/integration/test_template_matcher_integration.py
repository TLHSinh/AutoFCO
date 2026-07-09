from pathlib import Path
import unittest

from fc_auto.assets.template_asset_inventory import TemplateAssetInventory
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.vision.template_matcher import TemplateImage, TemplateMatcher


PROJECT_TEMPLATE_DIR = Path("assets/templates/fc_online")
PROJECT_REGION_CONFIG = Path("configs/regions/fc_online_regions.example.yaml")


class TemplateMatcherIntegrationTests(unittest.TestCase):
    def test_project_core_template_assets_load_read_only(self) -> None:
        inventory_report = TemplateAssetInventory(base_dir=PROJECT_TEMPLATE_DIR).inspect()
        required_reports = tuple(report for report in inventory_report.templates if report.required)
        stats_before = {
            report.filename: Path(report.expected_path).stat().st_mtime_ns
            for report in required_reports
            if Path(report.expected_path).exists()
        }
        matcher = TemplateMatcher(template_base_dir=PROJECT_TEMPLATE_DIR)

        loaded_templates = [
            matcher.load_template(report.filename)
            for report in required_reports
        ]

        stats_after = {
            report.filename: Path(report.expected_path).stat().st_mtime_ns
            for report in required_reports
            if Path(report.expected_path).exists()
        }
        self.assertEqual(stats_before, stats_after)
        self.assertTrue(all(template.width > 0 and template.height > 0 for template in loaded_templates))

    def test_region_config_safe_region_bounds_can_constrain_template_match(self) -> None:
        regions = RegionConfigLoader().load_from_path(PROJECT_REGION_CONFIG)
        buy_button_region = regions["R04"]
        matcher = TemplateMatcher(default_threshold=1.0)
        template = TemplateImage(
            name="synthetic_buy_button.png",
            width=2,
            height=2,
            pixels=((10, 90), (160, 240)),
        )
        target = _blank_target_for_region(buy_button_region.right + 5, buy_button_region.bottom + 5)
        target = _paste_template(target, template, x=buy_button_region.x, y=buy_button_region.y)

        result = matcher.match(
            target,
            template,
            search_region=buy_button_region,
            threshold=1.0,
            metadata={"semantic_action": "buy.open_dialog"},
        )

        self.assertTrue(result.matched)
        self.assertEqual((buy_button_region.x, buy_button_region.y), (result.x, result.y))
        self.assertEqual("R04", result.search_region.region_id)
        self.assertEqual("buy.open_dialog", result.metadata["semantic_action"])

    def test_region_context_disambiguates_identical_semantic_buttons(self) -> None:
        regions = RegionConfigLoader().load_from_path(PROJECT_REGION_CONFIG)
        sell_button_region = regions["R05"]
        sell_confirm_region = regions["S05"]
        matcher = TemplateMatcher(default_threshold=1.0)
        semantic_button = TemplateImage(
            name="sell_semantic_button.png",
            width=2,
            height=2,
            pixels=((15, 45), (90, 135)),
        )
        target_width = max(sell_button_region.right, sell_confirm_region.right) + 5
        target_height = max(sell_button_region.bottom, sell_confirm_region.bottom) + 5
        target = _blank_target_for_region(target_width, target_height)
        target = _paste_template(target, semantic_button, x=sell_button_region.x, y=sell_button_region.y)
        target = _paste_template(target, semantic_button, x=sell_confirm_region.x, y=sell_confirm_region.y)

        open_result = matcher.match(target, semantic_button, search_region=sell_button_region)
        confirm_result = matcher.match(target, semantic_button, search_region=sell_confirm_region)

        self.assertTrue(open_result.matched)
        self.assertTrue(confirm_result.matched)
        self.assertEqual((sell_button_region.x, sell_button_region.y), (open_result.x, open_result.y))
        self.assertEqual((sell_confirm_region.x, sell_confirm_region.y), (confirm_result.x, confirm_result.y))

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = Path("src/fc_auto/vision/template_matcher.py").read_text(encoding="utf-8")
        for forbidden in (
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "ActionExecutor",
            "popup_detector",
            "ReadProcessMemory",
            "CreateRemoteThread",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)


def _blank_target_for_region(width: int, height: int) -> tuple[tuple[int, ...], ...]:
    return tuple(tuple(0 for _ in range(width)) for _ in range(height))


def _paste_template(
    target: tuple[tuple[int, ...], ...],
    template: TemplateImage,
    *,
    x: int,
    y: int,
) -> tuple[tuple[int, ...], ...]:
    mutable = [list(row) for row in target]
    for row_index, template_row in enumerate(template.pixels):
        for column_index, pixel in enumerate(template_row):
            mutable[y + row_index][x + column_index] = pixel
    return tuple(tuple(row) for row in mutable)


if __name__ == "__main__":
    unittest.main()
