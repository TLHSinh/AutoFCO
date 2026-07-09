from pathlib import Path
import inspect
import tempfile
import unittest

from fc_auto.assets import annotated_screenshot_registry as registry_module
from fc_auto.assets.annotated_screenshot_registry import (
    AnnotatedScreenshotAsset,
    AnnotatedScreenshotRegistry,
    expected_annotated_screenshots,
)
from fc_auto.domain.errors import AssetValidationError


class AnnotatedScreenshotRegistryTests(unittest.TestCase):
    def test_expected_asset_list_contains_three_annotated_screenshots(self) -> None:
        assets = expected_annotated_screenshots()

        self.assertEqual(3, len(assets))
        self.assertEqual(
            {
                "favorite_players_page_annotated.png",
                "buy_player_window_annotated.png",
                "sell_player_window_annotated.png",
            },
            {asset.filename for asset in assets},
        )

    def test_favorite_annotated_asset_maps_to_r01_through_r05(self) -> None:
        favorite = expected_annotated_screenshots()[0]

        self.assertEqual(("R01", "R02", "R03", "R04", "R05"), favorite.related_region_codes)

    def test_buy_annotated_asset_maps_to_b01_through_b08(self) -> None:
        buy = expected_annotated_screenshots()[1]

        self.assertEqual(("B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08"), buy.related_region_codes)

    def test_sell_annotated_asset_maps_to_s01_through_s08(self) -> None:
        sell = expected_annotated_screenshots()[2]

        self.assertEqual(("S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08"), sell.related_region_codes)

    def test_validator_reports_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            registry = AnnotatedScreenshotRegistry(base_dir=tmp_dir)

            reports = registry.validate()

        self.assertEqual(3, len(reports))
        self.assertTrue(all(report.status == "missing" for report in reports))
        self.assertTrue(all(not report.exists for report in reports))

    def test_strict_mode_raises_clear_error_for_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            registry = AnnotatedScreenshotRegistry(base_dir=tmp_dir)

            with self.assertRaisesRegex(AssetValidationError, "Annotated screenshot validation failed"):
                registry.validate(strict=True)

    def test_validator_reports_present_non_empty_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            asset = AnnotatedScreenshotAsset(
                asset_id="sample",
                filename="sample.png",
                related_region_codes=("R01",),
            )
            (base_dir / asset.filename).write_bytes(b"not really image bytes")
            registry = AnnotatedScreenshotRegistry(base_dir=base_dir, assets=(asset,))

            report = registry.validate(strict=True)[0]

        self.assertTrue(report.exists)
        self.assertEqual("present", report.status)
        self.assertIn("non-empty", report.message)

    def test_validator_reports_empty_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            asset = AnnotatedScreenshotAsset("sample", "sample.png", ("R01",))
            (base_dir / asset.filename).write_bytes(b"")
            registry = AnnotatedScreenshotRegistry(base_dir=base_dir, assets=(asset,))

            report = registry.validate()[0]

        self.assertTrue(report.exists)
        self.assertEqual("empty", report.status)

    def test_validator_reports_unsupported_extension(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            asset = AnnotatedScreenshotAsset("sample", "sample.txt", ("R01",))
            registry = AnnotatedScreenshotRegistry(base_dir=tmp_dir, assets=(asset,))

            report = registry.validate()[0]

        self.assertEqual("invalid_extension", report.status)
        self.assertIn("Unsupported", report.message)

    def test_report_serialization_is_stable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            registry = AnnotatedScreenshotRegistry(base_dir=tmp_dir)

            report_dict = registry.validate()[0].to_dict()

        self.assertEqual(
            {
                "asset_id",
                "expected_path",
                "exists",
                "status",
                "message",
                "related_region_codes",
            },
            set(report_dict),
        )

    def test_registry_serialization_is_stable(self) -> None:
        registry = AnnotatedScreenshotRegistry(base_dir="assets/screenshots/annotated")

        registry_dict = registry.to_dict()

        self.assertEqual("assets\\screenshots\\annotated", registry_dict["base_dir"])
        self.assertEqual(3, len(registry_dict["assets"]))

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = inspect.getsource(registry_module)
        forbidden_imports = [
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "cv2",
            "ActionExecutor",
            "template_matcher",
            "popup_detector",
            "subprocess",
            "socket",
            "ctypes",
        ]
        for forbidden in forbidden_imports:
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
