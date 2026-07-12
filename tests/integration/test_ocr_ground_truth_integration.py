from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.ocr.ocr_calibration_report import OcrCalibrationReportService
from fc_auto.ocr.ocr_ground_truth import OcrGroundTruthComparisonService, load_ground_truth_file
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.ocr.supplied_image_ocr import SuppliedImageOcrPipeline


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


class OcrGroundTruthIntegrationTests(unittest.TestCase):
    def test_ground_truth_report_compares_generated_image_with_example_regions(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            image_path = temp_path / "generated.bmp"
            truth_path = temp_path / "truth.json"
            write_large_bmp(image_path)
            truth_path.write_text(
                json.dumps(
                    {
                        "workflow": "buy",
                        "expectations": {
                            "buy.max_price": {"parsed_price": 140_000_000_000_000},
                            "buy.price_input": {"raw_text": "150,000B"},
                            "buy.order_table_last_row": {"raw_text_contains": ["150,000B", "1"]},
                        },
                    }
                ),
                encoding="utf-8",
            )
            pipeline = SuppliedImageOcrPipeline(
                ocr_service=RegionAwareFakeOcrService(),  # type: ignore[arg-type]
                selected_engine="fake",
            )
            calibration_report = OcrCalibrationReportService(pipeline=pipeline).build_report(
                image_path,
                workflow="buy",
                backend="fake",
            )

            comparison = OcrGroundTruthComparisonService(load_ground_truth_file(truth_path)).compare_report(
                calibration_report
            )

            self.assertTrue(comparison.success)
            self.assertEqual(comparison.metadata["statuses"], {"parsed_price_match": 1, "match": 2})

    def test_source_safety_has_no_real_automation_or_capture_dependencies(self) -> None:
        sources = (
            Path("src/fc_auto/ocr/ocr_ground_truth.py"),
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
