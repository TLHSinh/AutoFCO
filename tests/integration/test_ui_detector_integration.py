from pathlib import Path
import unittest

from fc_auto.assets.template_asset_inventory import TemplateAssetInventory
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.safety.region_guard import SafeRegion
from fc_auto.vision.template_matcher import TemplateMatcher
from fc_auto.vision.ui_detector import UIDetector
from fc_auto.vision.ui_detector_scope import default_ui_detection_targets


PROJECT_TEMPLATE_DIR = Path("assets/templates/fc_online")
PROJECT_REGION_CONFIG = Path("configs/regions/fc_online_regions.example.yaml")


class UIDetectorIntegrationTests(unittest.TestCase):
    def test_project_core_template_assets_load_read_only_through_detector_matcher(self) -> None:
        inventory_report = TemplateAssetInventory(base_dir=PROJECT_TEMPLATE_DIR).inspect()
        required_reports = tuple(report for report in inventory_report.templates if report.required)
        stats_before = {
            report.filename: Path(report.expected_path).stat().st_mtime_ns
            for report in required_reports
            if Path(report.expected_path).exists()
        }
        detector = UIDetector(matcher=TemplateMatcher(template_base_dir=PROJECT_TEMPLATE_DIR))

        loaded = [detector.matcher.load_template(report.filename) for report in required_reports]

        stats_after = {
            report.filename: Path(report.expected_path).stat().st_mtime_ns
            for report in required_reports
            if Path(report.expected_path).exists()
        }
        self.assertEqual(stats_before, stats_after)
        self.assertTrue(all(template.width > 0 and template.height > 0 for template in loaded))

    def test_detect_buy_confirm_with_loaded_region_config_and_supplied_image(self) -> None:
        regions = RegionConfigLoader().load_from_path(PROJECT_REGION_CONFIG)
        detector = UIDetector(
            matcher=TemplateMatcher(template_base_dir=PROJECT_TEMPLATE_DIR, default_threshold=1.0)
        )
        template = detector.matcher.load_template("buy_confirm_button.png")
        region = regions["B05"] if _fits(template, regions["B05"]) else regions["B01"]
        target = _blank_target(region.right + 5, region.bottom + 5)
        target = _paste(target, template.pixels, x=region.x, y=region.y)

        result = detector.detect("buy_confirm_button", target, regions, threshold=1.0)

        self.assertTrue(result.matched)
        self.assertIn(result.region_id, {"B05", "B01"})
        self.assertEqual("buy_confirm_button.png", result.template_name)

    def test_default_scope_detects_all_targets_with_loaded_config_and_generated_images(self) -> None:
        regions = RegionConfigLoader().load_from_path(PROJECT_REGION_CONFIG)
        template_dir = _GeneratedTemplateDirectory.from_targets(default_ui_detection_targets())
        self.addCleanup(template_dir.cleanup)
        detector = UIDetector(
            matcher=TemplateMatcher(template_base_dir=template_dir.path, default_threshold=1.0)
        )
        target = _build_target_for_regions(
            tuple(regions[region_id] for target_spec in default_ui_detection_targets() for region_id in target_spec.all_region_ids())
        )

        results = detector.detect_all(target, regions, threshold=1.0)

        self.assertEqual(len(default_ui_detection_targets()), len(results))
        self.assertTrue(all(result.matched for result in results))

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = Path("src/fc_auto/vision/ui_detector.py").read_text(encoding="utf-8")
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


class _GeneratedTemplateDirectory:
    def __init__(self, path: Path, cleanup_callback) -> None:
        self.path = path
        self.cleanup = cleanup_callback

    @classmethod
    def from_targets(cls, targets) -> "_GeneratedTemplateDirectory":
        import tempfile
        from PIL import Image

        temp_dir = tempfile.TemporaryDirectory()
        path = Path(temp_dir.name)
        filenames = {filename for target in targets for filename in target.template_filenames}
        for filename in filenames:
            image = Image.new("L", (1, 1))
            image.putdata([255])
            image.save(path / filename)
        return cls(path, temp_dir.cleanup)


def _fits(template, region: SafeRegion) -> bool:
    return template.width <= region.width and template.height <= region.height


def _blank_target(width: int, height: int) -> tuple[tuple[int, ...], ...]:
    return tuple(tuple(0 for _ in range(width)) for _ in range(height))


def _paste(
    target: tuple[tuple[int, ...], ...],
    pixels: tuple[tuple[int, ...], ...],
    *,
    x: int,
    y: int,
) -> tuple[tuple[int, ...], ...]:
    mutable = [list(row) for row in target]
    for row_index, row in enumerate(pixels):
        for column_index, pixel in enumerate(row):
            mutable[y + row_index][x + column_index] = pixel
    return tuple(tuple(row) for row in mutable)


def _build_target_for_regions(regions: tuple[SafeRegion, ...]) -> tuple[tuple[int, ...], ...]:
    width = max(region.right for region in regions) + 5
    height = max(region.bottom for region in regions) + 5
    mutable = [list(row) for row in _blank_target(width, height)]
    for region in regions:
        mutable[region.y][region.x] = 255
    return tuple(tuple(row) for row in mutable)


if __name__ == "__main__":
    unittest.main()
