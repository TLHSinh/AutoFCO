from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.domain.errors import OcrEngineError, SuppliedImageOcrError
from fc_auto.ocr.ocr_backend_factory import OcrBackendFactory
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.ocr.supplied_image_ocr import SuppliedImageOcrPipeline, load_supplied_image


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
    def __init__(self, text_by_region: dict[str, str], *, error: OcrEngineError | None = None) -> None:
        self.text_by_region = text_by_region
        self.error = error
        self.calls: list[tuple[str, int, int]] = []

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        self.calls.append((region_name, frame.width, frame.height))
        if self.error is not None:
            raise self.error
        text = self.text_by_region.get(region_name, "")
        return [
            OcrResult(
                raw_text=text,
                normalized_text=text.strip() or None,
                numeric_value=None,
                confidence=0.91,
                region_name=region_name,
                engine_name="fake",
            )
        ]


def write_dummy_file(directory: Path) -> Path:
    path = directory / "image.fake"
    path.write_bytes(b"fake")
    return path


class SuppliedImageOcrPipelineTests(unittest.TestCase):
    def make_pipeline(self, service: FakeOcrService | None) -> SuppliedImageOcrPipeline:
        return SuppliedImageOcrPipeline(
            ocr_service=service,  # type: ignore[arg-type]
            region_loader=StaticRegionLoader(make_region_config()),  # type: ignore[arg-type]
            image_loader=lambda path: make_frame(),
        )

    def test_buy_max_price_maps_to_b02_and_parses_price(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = write_dummy_file(Path(temp_dir))
            service = FakeOcrService({"B02": "140,000B"})

            result = self.make_pipeline(service).read_target(image_path, "buy.max_price")

            self.assertTrue(result.success)
            self.assertEqual(result.region_id, "B02")
            self.assertEqual(result.parsed_price, 140_000_000_000_000)
            self.assertEqual(service.calls, [("B02", 5, 5)])

    def test_sell_min_price_maps_to_s02_and_parses_price(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            result = self.make_pipeline(FakeOcrService({"S02": "114000B"})).read_target(
                write_dummy_file(Path(temp_dir)),
                "sell.min_price",
            )

            self.assertTrue(result.success)
            self.assertEqual(result.region_id, "S02")
            self.assertEqual(result.parsed_price, 114_000_000_000_000)

    def test_price_input_targets_parse_price(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = write_dummy_file(Path(temp_dir))
            pipeline = self.make_pipeline(FakeOcrService({"B03": "150,000B", "S03": "110,000B"}))

            buy_result = pipeline.read_target(image_path, "buy.price_input")
            sell_result = pipeline.read_target(image_path, "sell.price_input")

            self.assertEqual(buy_result.region_id, "B03")
            self.assertEqual(buy_result.parsed_price, 150_000_000_000_000)
            self.assertEqual(sell_result.region_id, "S03")
            self.assertEqual(sell_result.parsed_price, 110_000_000_000_000)

    def test_order_table_targets_return_raw_ocr_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = write_dummy_file(Path(temp_dir))
            pipeline = self.make_pipeline(FakeOcrService({"B08": "150,000B qty 1", "S08": "110,000B qty 1"}))

            buy_result = pipeline.read_target(image_path, "buy.order_table_last_row")
            sell_result = pipeline.read_target(image_path, "sell.order_table_first_row")

            self.assertTrue(buy_result.success)
            self.assertEqual(buy_result.region_id, "B08")
            self.assertEqual(buy_result.raw_text, "150,000B qty 1")
            self.assertIsNone(buy_result.parsed_price)
            self.assertTrue(sell_result.success)
            self.assertEqual(sell_result.region_id, "S08")

    def test_unknown_target_raises_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(Exception, "Unknown OCR read contract"):
                self.make_pipeline(FakeOcrService({})).read_target(write_dummy_file(Path(temp_dir)), "buy.unknown")

    def test_missing_image_raises_clear_error(self) -> None:
        with self.assertRaisesRegex(SuppliedImageOcrError, "does not exist"):
            self.make_pipeline(FakeOcrService({})).read_target("missing.png", "buy.max_price")

    def test_unparsable_price_returns_failure_result(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            result = self.make_pipeline(FakeOcrService({"B02": "abc"})).read_target(
                write_dummy_file(Path(temp_dir)),
                "buy.max_price",
            )

            self.assertFalse(result.success)
            self.assertIn("could not be parsed", result.message)

    def test_ocr_dependency_unavailable_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            result = self.make_pipeline(None).read_target(write_dummy_file(Path(temp_dir)), "buy.max_price")

            self.assertFalse(result.success)
            self.assertIn("not configured", result.message)

    def test_unavailable_selected_backend_is_reported_clearly(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            backend = OcrBackendFactory(module_checker=lambda name: False).create_service("paddle")
            pipeline = SuppliedImageOcrPipeline(
                ocr_service=backend.ocr_service,
                region_loader=StaticRegionLoader(make_region_config()),  # type: ignore[arg-type]
                image_loader=lambda path: make_frame(),
                selected_engine=backend.selected_engine,
                engine_status=backend.status.to_dict(),
            )

            result = pipeline.read_target(write_dummy_file(Path(temp_dir)), "buy.max_price")

            self.assertFalse(result.success)
            self.assertIn("unavailable", result.message)
            self.assertEqual(result.metadata["selected_engine"], "paddle")
            self.assertFalse(result.metadata["engine_status"]["available"])

    def test_pipeline_uses_fake_backend_from_factory(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            backend = OcrBackendFactory().create_service("fake")
            pipeline = SuppliedImageOcrPipeline(
                ocr_service=backend.ocr_service,
                region_loader=StaticRegionLoader(make_region_config()),  # type: ignore[arg-type]
                image_loader=lambda path: make_frame(),
                selected_engine=backend.selected_engine,
                engine_status=backend.status.to_dict(),
            )

            result = pipeline.read_target(write_dummy_file(Path(temp_dir)), "buy.max_price")

            self.assertTrue(result.success)
            self.assertEqual(result.parsed_price, 140_000_000_000_000)
            self.assertEqual(result.metadata["selected_engine"], "fake")
            self.assertEqual(result.metadata["engine_names"], ("fake",))

    def test_selected_preprocessing_mode_is_applied_and_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = write_dummy_file(Path(temp_dir))
            service = FakeOcrService({"B02": "140,000B"})
            pipeline = self.make_pipeline(service)

            result = pipeline.read_target(image_path, "buy.max_price", preprocessing_mode="scale_2x")

            self.assertTrue(result.success)
            self.assertEqual(service.calls, [("B02", 10, 10)])
            self.assertEqual(result.metadata["preprocessing"]["mode"], "scale_2x")
            self.assertEqual(result.metadata["preprocessing"]["output_width"], 10)

    def test_compare_preprocessing_returns_multiple_results(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = write_dummy_file(Path(temp_dir))
            service = FakeOcrService({"B02": "140,000B"})
            pipeline = self.make_pipeline(service)

            report = pipeline.compare_preprocessing(
                image_path,
                "buy.max_price",
                preprocessing_modes=("none", "grayscale", "scale_2x"),
            )

            self.assertTrue(report.success)
            self.assertEqual(len(report.results), 3)
            self.assertEqual(
                [result.metadata["preprocessing"]["mode"] for result in report.results],
                ["none", "grayscale", "scale_2x"],
            )
            self.assertEqual(report.metadata["compare_preprocessing"], True)

    def test_ocr_service_error_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            service = FakeOcrService({}, error=OcrEngineError("backend missing"))

            result = self.make_pipeline(service).read_target(write_dummy_file(Path(temp_dir)), "buy.max_price")

            self.assertFalse(result.success)
            self.assertIn("OCR service failed", result.message)

    def test_result_to_dict_is_stable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            result = self.make_pipeline(FakeOcrService({"B02": "140,000B"})).read_target(
                write_dummy_file(Path(temp_dir)),
                "buy.max_price",
            )

            data = result.to_dict()

            self.assertEqual(data["target_id"], "buy.max_price")
            self.assertEqual(data["region_id"], "B02")
            self.assertEqual(data["parsed_price"], 140_000_000_000_000)
            self.assertEqual(data["region_bounds"], {"x": 1, "y": 1, "width": 5, "height": 5})
            self.assertEqual(data["metadata"]["selected_engine"], "none")
            self.assertEqual(data["metadata"]["engine_names"], ("fake",))
            self.assertEqual(data["metadata"]["preprocessing"]["mode"], "none")
            self.assertEqual(data["metadata"]["parse_success"], True)

    def test_load_supplied_image_supports_uncompressed_bmp_without_pillow(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "one_pixel.bmp"
            path.write_bytes(
                b"BM"
                + (58).to_bytes(4, "little")
                + b"\x00\x00\x00\x00"
                + (54).to_bytes(4, "little")
                + (40).to_bytes(4, "little")
                + (1).to_bytes(4, "little", signed=True)
                + (1).to_bytes(4, "little", signed=True)
                + (1).to_bytes(2, "little")
                + (24).to_bytes(2, "little")
                + (0).to_bytes(4, "little")
                + (4).to_bytes(4, "little")
                + b"\x00" * 16
                + b"\x00\x00\x00\x00"
            )

            frame = load_supplied_image(path)

            self.assertEqual(frame.width, 1)
            self.assertEqual(frame.height, 1)

    def test_source_safety_has_no_capture_action_executor_popup_or_input_dependencies(self) -> None:
        source = Path("src/fc_auto/ocr/supplied_image_ocr.py").read_text(encoding="utf-8")
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "mss",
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
