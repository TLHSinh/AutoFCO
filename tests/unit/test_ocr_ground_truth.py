from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.ocr.ocr_calibration_report import OcrCalibrationReportService
from fc_auto.ocr.ocr_ground_truth import (
    OcrGroundTruthComparisonService,
    OcrGroundTruthExpectation,
    expectation_from_assignment,
    expectations_from_dict,
    load_ground_truth_file,
)
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.ocr.supplied_image_ocr import SuppliedImageOcrPipeline


def make_frame(width: int = 40, height: int = 40) -> ImageFrame:
    return ImageFrame(
        data=b"\x00\x00\x00\xff" * width * height,
        width=width,
        height=height,
        pixel_format="BGRA",
        metadata={"source": "unit"},
    )


def make_region_config() -> dict[str, object]:
    return {
        "regions": {
            "B02": {"x": 1, "y": 1, "width": 5, "height": 5, "usage": ["ocr"]},
            "B03": {"x": 2, "y": 2, "width": 5, "height": 5, "usage": ["ocr"]},
            "B08": {"x": 3, "y": 3, "width": 5, "height": 5, "usage": ["ocr"]},
            "S02": {"x": 4, "y": 4, "width": 5, "height": 5, "usage": ["ocr"]},
            "S03": {"x": 5, "y": 5, "width": 5, "height": 5, "usage": ["ocr"]},
            "S08": {"x": 6, "y": 6, "width": 5, "height": 5, "usage": ["ocr"]},
        }
    }


class StaticRegionLoader:
    def __init__(self, data: dict[str, object]) -> None:
        from fc_auto.safety.region_config_loader import RegionConfigLoader

        self._regions = RegionConfigLoader().load_from_dict(data)

    def load_from_path(self, path: Path | str):  # type: ignore[no-untyped-def]
        return self._regions


class FakeOcrService:
    def __init__(self, text_by_region: dict[str, str]) -> None:
        self.text_by_region = text_by_region

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        text = self.text_by_region.get(region_name, "")
        return [
            OcrResult(
                raw_text=text,
                normalized_text=text.strip() or None,
                numeric_value=None,
                confidence=0.9,
                region_name=region_name,
                engine_name="fake",
            )
        ]


def write_dummy_file(directory: Path) -> Path:
    path = directory / "image.fake"
    path.write_bytes(b"fake")
    return path


def make_report(text_by_region: dict[str, str], target_ids: tuple[str, ...]):
    with tempfile.TemporaryDirectory() as temp_dir:
        pipeline = SuppliedImageOcrPipeline(
            ocr_service=FakeOcrService(text_by_region),  # type: ignore[arg-type]
            region_loader=StaticRegionLoader(make_region_config()),  # type: ignore[arg-type]
            image_loader=lambda path: make_frame(),
            selected_engine="fake",
        )
        return OcrCalibrationReportService(pipeline=pipeline).build_report(
            write_dummy_file(Path(temp_dir)),
            target_ids=target_ids,
            backend="fake",
        )


class OcrGroundTruthTests(unittest.TestCase):
    def test_load_ground_truth_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "truth.json"
            path.write_text(
                json.dumps(
                    {
                        "image": "optional.png",
                        "workflow": "buy",
                        "expectations": {
                            "buy.max_price": {
                                "raw_text": "140,000B",
                                "parsed_price": 140_000_000_000_000,
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )

            expectations = load_ground_truth_file(path)

            self.assertEqual(expectations["buy.max_price"].raw_text, "140,000B")
            self.assertEqual(expectations["buy.max_price"].parsed_price, 140_000_000_000_000)

    def test_compare_price_parsed_match(self) -> None:
        report = make_report({"B02": "140,000B"}, ("buy.max_price",))
        comparison = OcrGroundTruthComparisonService(
            {"buy.max_price": OcrGroundTruthExpectation("buy.max_price", parsed_price=140_000_000_000_000)}
        ).compare_report(report)

        self.assertTrue(comparison.success)
        self.assertEqual(comparison.results[0].status, "parsed_price_match")

    def test_compare_price_parsed_mismatch(self) -> None:
        report = make_report({"B02": "140,000B"}, ("buy.max_price",))
        comparison = OcrGroundTruthComparisonService(
            {"buy.max_price": OcrGroundTruthExpectation("buy.max_price", parsed_price=150_000_000_000_000)}
        ).compare_report(report)

        self.assertFalse(comparison.success)
        self.assertEqual(comparison.results[0].status, "parsed_price_mismatch")

    def test_compare_raw_text_match(self) -> None:
        report = make_report({"S02": "114000B"}, ("sell.min_price",))
        comparison = OcrGroundTruthComparisonService(
            {"sell.min_price": OcrGroundTruthExpectation("sell.min_price", raw_text="114000B")}
        ).compare_report(report)

        self.assertTrue(comparison.success)
        self.assertEqual(comparison.results[0].status, "match")

    def test_compare_raw_text_mismatch(self) -> None:
        report = make_report({"S02": "114000B"}, ("sell.min_price",))
        comparison = OcrGroundTruthComparisonService(
            {"sell.min_price": OcrGroundTruthExpectation("sell.min_price", raw_text="110000B")}
        ).compare_report(report)

        self.assertFalse(comparison.success)
        self.assertEqual(comparison.results[0].status, "raw_text_mismatch")

    def test_compare_order_table_raw_text_contains_success(self) -> None:
        report = make_report({"B08": "150,000B qty 1"}, ("buy.order_table_last_row",))
        comparison = OcrGroundTruthComparisonService(
            {
                "buy.order_table_last_row": OcrGroundTruthExpectation(
                    "buy.order_table_last_row",
                    raw_text_contains=("150,000B", "1"),
                )
            }
        ).compare_report(report)

        self.assertTrue(comparison.success)
        self.assertEqual(comparison.results[0].status, "match")

    def test_compare_order_table_raw_text_contains_failure(self) -> None:
        report = make_report({"B08": "150,000B qty 1"}, ("buy.order_table_last_row",))
        comparison = OcrGroundTruthComparisonService(
            {
                "buy.order_table_last_row": OcrGroundTruthExpectation(
                    "buy.order_table_last_row",
                    raw_text_contains=("150,000B", "missing"),
                )
            }
        ).compare_report(report)

        self.assertFalse(comparison.success)
        self.assertEqual(comparison.results[0].status, "raw_text_mismatch")

    def test_missing_expected_is_reported(self) -> None:
        report = make_report({"B02": "140,000B"}, ("buy.max_price",))
        comparison = OcrGroundTruthComparisonService({}).compare_report(report)

        self.assertFalse(comparison.success)
        self.assertEqual(comparison.results[0].status, "missing_expected")

    def test_missing_actual_is_reported(self) -> None:
        report = make_report({"B02": "140,000B"}, ("buy.max_price",))
        comparison = OcrGroundTruthComparisonService(
            {"sell.min_price": OcrGroundTruthExpectation("sell.min_price", raw_text="114000B")}
        ).compare_report(report)

        statuses = {result.target_id: result.status for result in comparison.results}
        self.assertEqual(statuses["sell.min_price"], "missing_actual")

    def test_parse_failed_is_reported_for_price_targets(self) -> None:
        report = make_report({"B02": "abc"}, ("buy.max_price",))
        comparison = OcrGroundTruthComparisonService(
            {"buy.max_price": OcrGroundTruthExpectation("buy.max_price", parsed_price=140_000_000_000_000)}
        ).compare_report(report)

        self.assertFalse(comparison.success)
        self.assertEqual(comparison.results[0].status, "parse_failed")

    def test_report_to_dict_is_stable(self) -> None:
        report = make_report({"B02": "140,000B"}, ("buy.max_price",))
        comparison = OcrGroundTruthComparisonService(
            {"buy.max_price": OcrGroundTruthExpectation("buy.max_price", parsed_price=140_000_000_000_000)}
        ).compare_report(report)

        data = comparison.to_dict()

        self.assertEqual(data["workflow"], "all")
        self.assertTrue(data["success"])
        self.assertEqual(data["results"][0]["target_id"], "buy.max_price")
        self.assertEqual(data["results"][0]["status"], "parsed_price_match")

    def test_expectation_from_assignment_supports_raw_text_and_numeric_price(self) -> None:
        price = expectation_from_assignment("buy.max_price=140000000000000")
        raw = expectation_from_assignment("buy.order_table_last_row=150,000B qty 1")

        self.assertEqual(price.parsed_price, 140_000_000_000_000)
        self.assertEqual(raw.raw_text, "150,000B qty 1")

    def test_expectations_from_dict_accepts_direct_expectation_mapping(self) -> None:
        expectations = expectations_from_dict({"buy.max_price": {"raw_text": "140,000B"}})

        self.assertEqual(expectations["buy.max_price"].raw_text, "140,000B")

    def test_source_safety_has_no_real_input_or_process_dependencies(self) -> None:
        source = Path("src/fc_auto/ocr/ocr_ground_truth.py").read_text(encoding="utf-8")
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "mss",
            "capture_full_screen",
            "capture_monitor",
            "PopupDetector",
            "popup_detector",
            "memory",
            "packet",
            "process injection",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
