from __future__ import annotations

import tempfile
import unittest
import importlib.util
from pathlib import Path

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.ocr.supplied_image_ocr import SuppliedImageOcrPipeline


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class RegionAwareFakeOcrService:
    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        text_by_region = {
            "B02": "140,000B",
            "B03": "150,000B",
            "B08": "150,000B qty 1",
            "S02": "114000B",
            "S03": "110000B",
            "S08": "110000B qty 1",
        }
        text = text_by_region[region_name]
        return [
            OcrResult(
                raw_text=text,
                normalized_text=text,
                numeric_value=None,
                confidence=0.95,
                region_name=region_name,
                engine_name="fake",
            )
        ]


def write_large_bmp(path: Path, width: int = 1917, height: int = 1117) -> None:
    row_stride = ((width * 24 + 31) // 32) * 4
    pixel_size = row_stride * height
    header = (
        b"BM"
        + (54 + pixel_size).to_bytes(4, "little")
        + b"\x00\x00\x00\x00"
        + (54).to_bytes(4, "little")
        + (40).to_bytes(4, "little")
        + width.to_bytes(4, "little", signed=True)
        + height.to_bytes(4, "little", signed=True)
        + (1).to_bytes(2, "little")
        + (24).to_bytes(2, "little")
        + (0).to_bytes(4, "little")
        + pixel_size.to_bytes(4, "little")
        + b"\x00" * 16
    )
    path.write_bytes(header + (b"\x00" * pixel_size))


class SuppliedImageOcrIntegrationTests(unittest.TestCase):
    def test_pipeline_reads_generated_image_with_example_regions_and_fake_ocr(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "generated.bmp"
            write_large_bmp(image_path)
            pipeline = SuppliedImageOcrPipeline(ocr_service=RegionAwareFakeOcrService())  # type: ignore[arg-type]

            report = pipeline.read_targets(image_path, ["buy.max_price", "sell.min_price"])

            self.assertTrue(report.success)
            self.assertEqual(report.results[0].region_id, "B02")
            self.assertEqual(report.results[0].parsed_price, 140_000_000_000_000)
            self.assertEqual(report.results[1].region_id, "S02")
            self.assertEqual(report.results[1].parsed_price, 114_000_000_000_000)

    def test_pipeline_compares_preprocessing_modes_with_generated_image(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "generated.bmp"
            write_large_bmp(image_path)
            pipeline = SuppliedImageOcrPipeline(ocr_service=RegionAwareFakeOcrService())  # type: ignore[arg-type]

            report = pipeline.compare_preprocessing(
                image_path,
                "buy.max_price",
                preprocessing_modes=("none", "scale_2x"),
            )

            self.assertTrue(report.success)
            self.assertEqual([result.metadata["preprocessing"]["mode"] for result in report.results], ["none", "scale_2x"])
            self.assertEqual(report.results[1].metadata["preprocessing"]["output_width"], 284)

    def test_script_is_importable_and_no_image_mode_is_non_failing(self) -> None:
        script_path = PROJECT_ROOT / "scripts" / "check_supplied_image_ocr.py"
        spec = importlib.util.spec_from_file_location("check_supplied_image_ocr", script_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)

        self.assertEqual(script.main(["missing_optional.png"]), 0)

    def test_project_reference_screenshots_can_be_inspected_read_only_when_present(self) -> None:
        image_path = PROJECT_ROOT / "assets" / "screenshots" / "reference" / "buy_player_window.png"
        if not image_path.exists():
            self.skipTest("Optional project reference screenshot is not present.")
        pipeline = SuppliedImageOcrPipeline(ocr_service=RegionAwareFakeOcrService())  # type: ignore[arg-type]

        result = pipeline.read_target(image_path, "buy.max_price")

        self.assertEqual(result.region_id, "B02")
        self.assertTrue(result.success)

    def test_source_safety_has_no_real_automation_or_capture_dependencies(self) -> None:
        sources = (
            Path("src/fc_auto/ocr/ocr_preprocessing.py"),
            Path("src/fc_auto/ocr/supplied_image_ocr.py"),
            Path("scripts/check_supplied_image_ocr.py"),
        )
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "mss",
            "capture_full_screen",
            "capture_monitor",
            "PopupDetector",
            "popup_detector",
            "anti-cheat",
        )
        for path in sources:
            source = path.read_text(encoding="utf-8")
            for token in forbidden:
                with self.subTest(path=str(path), token=token):
                    self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
