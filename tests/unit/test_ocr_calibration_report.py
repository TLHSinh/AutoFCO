from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.ocr.ocr_calibration_report import (
    ALL_OCR_TARGETS,
    BUY_OCR_TARGETS,
    SELL_OCR_TARGETS,
    OcrCalibrationReportService,
    targets_for_workflow,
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


class ModeAwareFakeOcrService:
    def __init__(self, text_by_region: dict[str, str], mode_text_by_region: dict[tuple[str, str], str] | None = None) -> None:
        self.text_by_region = text_by_region
        self.mode_text_by_region = mode_text_by_region or {}

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        preprocessing = frame.metadata.get("preprocessing", {})
        mode = preprocessing.get("mode", "none") if isinstance(preprocessing, dict) else "none"
        text = self.mode_text_by_region.get((region_name, mode), self.text_by_region.get(region_name, ""))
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


def make_pipeline(service: ModeAwareFakeOcrService) -> SuppliedImageOcrPipeline:
    return SuppliedImageOcrPipeline(
        ocr_service=service,  # type: ignore[arg-type]
        region_loader=StaticRegionLoader(make_region_config()),  # type: ignore[arg-type]
        image_loader=lambda path: make_frame(),
        selected_engine="fake",
        engine_status={"engine": "fake", "available": True, "message": "fake"},
    )


class OcrCalibrationReportTests(unittest.TestCase):
    def test_targets_for_workflow_groups_are_stable(self) -> None:
        self.assertEqual(targets_for_workflow("buy"), BUY_OCR_TARGETS)
        self.assertEqual(targets_for_workflow("sell"), SELL_OCR_TARGETS)
        self.assertEqual(targets_for_workflow("all"), ALL_OCR_TARGETS)

    def test_calibration_report_for_buy_targets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            service = ModeAwareFakeOcrService(
                {"B02": "140,000B", "B03": "150,000B", "B08": "150,000B qty 1"}
            )
            report = OcrCalibrationReportService(pipeline=make_pipeline(service)).build_report(
                write_dummy_file(Path(temp_dir)),
                workflow="buy",
                backend="fake",
            )

            self.assertTrue(report.success)
            self.assertEqual([target.target_id for target in report.target_reports], list(BUY_OCR_TARGETS))
            self.assertEqual(report.target_reports[0].region_id, "B02")

    def test_calibration_report_for_sell_targets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            service = ModeAwareFakeOcrService(
                {"S02": "114000B", "S03": "110000B", "S08": "110000B qty 1"}
            )
            report = OcrCalibrationReportService(pipeline=make_pipeline(service)).build_report(
                write_dummy_file(Path(temp_dir)),
                workflow="sell",
                backend="fake",
            )

            self.assertTrue(report.success)
            self.assertEqual([target.target_id for target in report.target_reports], list(SELL_OCR_TARGETS))
            self.assertEqual(report.target_reports[-1].region_id, "S08")

    def test_calibration_report_for_all_targets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            service = ModeAwareFakeOcrService(
                {
                    "B02": "140,000B",
                    "B03": "150,000B",
                    "B08": "150,000B qty 1",
                    "S02": "114000B",
                    "S03": "110000B",
                    "S08": "110000B qty 1",
                }
            )
            report = OcrCalibrationReportService(pipeline=make_pipeline(service)).build_report(
                write_dummy_file(Path(temp_dir)),
                workflow="all",
                backend="fake",
            )

            self.assertTrue(report.success)
            self.assertEqual(len(report.target_reports), 6)
            self.assertEqual(report.metadata["targets"], ALL_OCR_TARGETS)

    def test_compare_preprocessing_returns_multiple_candidates_per_target(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            service = ModeAwareFakeOcrService({"B02": "140,000B"})
            report = OcrCalibrationReportService(pipeline=make_pipeline(service)).build_report(
                write_dummy_file(Path(temp_dir)),
                workflow="buy",
                target_ids=("buy.max_price",),
                preprocessing_modes=("none", "grayscale", "scale_2x"),
                backend="fake",
            )

            target_report = report.target_reports[0]
            self.assertTrue(target_report.success)
            self.assertEqual([candidate.preprocessing_mode for candidate in target_report.candidates], ["none", "grayscale", "scale_2x"])

    def test_best_result_prefers_parse_success_for_price_targets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            service = ModeAwareFakeOcrService(
                {"B02": "abc"},
                mode_text_by_region={("B02", "grayscale"): "140,000B"},
            )
            report = OcrCalibrationReportService(pipeline=make_pipeline(service)).build_report(
                write_dummy_file(Path(temp_dir)),
                target_ids=("buy.max_price",),
                preprocessing_modes=("none", "grayscale"),
                backend="fake",
            )

            target_report = report.target_reports[0]
            self.assertTrue(target_report.success)
            self.assertEqual(target_report.best_candidate.preprocessing_mode, "grayscale")
            self.assertEqual(target_report.best_candidate.result.parsed_price, 140_000_000_000_000)

    def test_order_table_target_keeps_raw_text_without_requiring_price_parse(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            service = ModeAwareFakeOcrService({"B08": "150,000B qty 1"})
            report = OcrCalibrationReportService(pipeline=make_pipeline(service)).build_report(
                write_dummy_file(Path(temp_dir)),
                target_ids=("buy.order_table_last_row",),
                backend="fake",
            )

            target_report = report.target_reports[0]
            self.assertTrue(target_report.success)
            self.assertEqual(target_report.best_candidate.result.raw_text, "150,000B qty 1")
            self.assertIsNone(target_report.best_candidate.result.parsed_price)

    def test_report_to_dict_is_stable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            service = ModeAwareFakeOcrService({"B02": "140,000B"})
            report = OcrCalibrationReportService(pipeline=make_pipeline(service)).build_report(
                write_dummy_file(Path(temp_dir)),
                target_ids=("buy.max_price",),
                preprocessing_modes=("none", "grayscale"),
                backend="fake",
            )

            data = report.to_dict()

            self.assertEqual(data["workflow"], "all")
            self.assertEqual(data["backend"], "fake")
            self.assertEqual(data["target_reports"][0]["best_mode"], "none")
            self.assertEqual(data["target_reports"][0]["best_result"]["parsed_price"], 140_000_000_000_000)

    def test_source_safety_has_no_real_input_or_process_dependencies(self) -> None:
        source = Path("src/fc_auto/ocr/ocr_calibration_report.py").read_text(encoding="utf-8")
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
