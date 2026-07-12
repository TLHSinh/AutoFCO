from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.domain.errors import SuppliedImageOcrError
from fc_auto.ocr.capture_to_ocr import CaptureToOcrDryRunService
from fc_auto.ocr.ocr_backend_factory import OcrBackendFactory
from fc_auto.ocr.ocr_result import OcrResult


def make_frame(width: int = 40, height: int = 40) -> ImageFrame:
    return ImageFrame(
        data=b"\x00\x00\x00\xff" * width * height,
        width=width,
        height=height,
        pixel_format="BGRA",
        metadata={"source": "fake_live_capture"},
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


class FakeScreenCaptureService:
    def __init__(self, frame: ImageFrame | None = None) -> None:
        self.frame = frame or make_frame()
        self.full_screen_calls = 0
        self.monitor_calls: list[int] = []

    def capture_full_screen(self) -> ImageFrame:
        self.full_screen_calls += 1
        return self.frame

    def capture_monitor(self, monitor_index: int) -> ImageFrame:
        self.monitor_calls.append(monitor_index)
        return self.frame


class FakeOcrService:
    def __init__(self, text_by_region: dict[str, str]) -> None:
        self.text_by_region = text_by_region
        self.calls: list[tuple[str, int, int]] = []

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        self.calls.append((region_name, frame.width, frame.height))
        text = self.text_by_region.get(region_name, "")
        return [
            OcrResult(
                raw_text=text,
                normalized_text=text.strip() or None,
                numeric_value=None,
                confidence=0.93,
                region_name=region_name,
                engine_name="fake",
            )
        ]


def make_service(
    *,
    capture: FakeScreenCaptureService | None = None,
    ocr: FakeOcrService | None = None,
    region_data: dict[str, object] | None = None,
) -> CaptureToOcrDryRunService:
    return CaptureToOcrDryRunService(
        screen_capture_service=capture or FakeScreenCaptureService(),  # type: ignore[arg-type]
        ocr_service=ocr,  # type: ignore[arg-type]
        region_loader=StaticRegionLoader(region_data or make_region_config()),  # type: ignore[arg-type]
        selected_engine="fake" if ocr is not None else "none",
        engine_status={"engine": "fake" if ocr is not None else "none", "available": True, "message": "fake"},
    )


class CaptureToOcrDryRunServiceTests(unittest.TestCase):
    def test_single_target_capture_to_ocr_works_with_fake_capture_and_fake_ocr(self) -> None:
        capture = FakeScreenCaptureService()
        ocr = FakeOcrService({"B02": "140,000B"})

        report = make_service(capture=capture, ocr=ocr).capture_targets(("buy.max_price",))

        self.assertTrue(report.success)
        self.assertEqual(capture.full_screen_calls, 1)
        self.assertEqual(report.results[0].region_id, "B02")
        self.assertEqual(report.results[0].parsed_price, 140_000_000_000_000)
        self.assertEqual(ocr.calls, [("B02", 5, 5)])

    def test_workflow_buy_capture_to_ocr_works_with_fake_capture_and_fake_ocr(self) -> None:
        ocr = FakeOcrService({"B02": "140,000B", "B03": "150,000B", "B08": "150,000B qty 1"})

        report = make_service(ocr=ocr).capture_workflow("buy")

        self.assertTrue(report.success)
        self.assertEqual([result.target_id for result in report.results], [
            "buy.max_price",
            "buy.price_input",
            "buy.order_table_last_row",
        ])

    def test_workflow_sell_capture_to_ocr_works_with_fake_capture_and_fake_ocr(self) -> None:
        ocr = FakeOcrService({"S02": "114000B", "S03": "110000B", "S08": "110000B qty 1"})

        report = make_service(ocr=ocr).capture_workflow("sell")

        self.assertTrue(report.success)
        self.assertEqual([result.region_id for result in report.results], ["S02", "S03", "S08"])

    def test_all_targets_capture_to_ocr_works_with_fake_capture_and_fake_ocr(self) -> None:
        ocr = FakeOcrService(
            {
                "B02": "140,000B",
                "B03": "150,000B",
                "B08": "150,000B qty 1",
                "S02": "114000B",
                "S03": "110000B",
                "S08": "110000B qty 1",
            }
        )

        report = make_service(ocr=ocr).capture_workflow("all")

        self.assertTrue(report.success)
        self.assertEqual(len(report.results), 6)
        self.assertEqual(report.metadata["live_capture_requested"], True)

    def test_selected_monitor_index_uses_capture_monitor(self) -> None:
        capture = FakeScreenCaptureService()
        ocr = FakeOcrService({"B02": "140,000B"})

        make_service(capture=capture, ocr=ocr).capture_targets(("buy.max_price",), monitor_index=2)

        self.assertEqual(capture.full_screen_calls, 0)
        self.assertEqual(capture.monitor_calls, [2])

    def test_save_crops_writes_only_to_requested_output_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "exports" / "captures"
            report = make_service(ocr=FakeOcrService({"B02": "140,000B"})).capture_targets(
                ("buy.max_price",),
                save_crops=True,
                crop_output_dir=output_dir,
            )

            crop_path = Path(report.results[0].crop_saved_path or "")
            self.assertTrue(crop_path.exists())
            self.assertTrue(crop_path.is_relative_to(output_dir))
            self.assertNotIn("assets", crop_path.parts)

    def test_missing_region_reports_clear_error(self) -> None:
        region_data = {
            "regions": {
                "B02": {"x": 1, "y": 1, "width": 5, "height": 5, "usage": ["ocr"]},
            }
        }

        with self.assertRaisesRegex(SuppliedImageOcrError, "not configured"):
            make_service(ocr=FakeOcrService({"S02": "114000B"}), region_data=region_data).capture_targets(
                ("sell.min_price",)
            )

    def test_unavailable_ocr_backend_reports_cleanly(self) -> None:
        backend = OcrBackendFactory(module_checker=lambda name: False).create_service("paddle")
        service = CaptureToOcrDryRunService(
            screen_capture_service=FakeScreenCaptureService(),  # type: ignore[arg-type]
            ocr_service=backend.ocr_service,
            region_loader=StaticRegionLoader(make_region_config()),  # type: ignore[arg-type]
            selected_engine=backend.selected_engine,
            engine_status=backend.status.to_dict(),
        )

        report = service.capture_targets(("buy.max_price",))

        self.assertFalse(report.success)
        self.assertIn("unavailable", report.results[0].message)
        self.assertEqual(report.results[0].metadata["selected_engine"], "paddle")

    def test_preprocessing_mode_is_applied(self) -> None:
        ocr = FakeOcrService({"B02": "140,000B"})

        report = make_service(ocr=ocr).capture_targets(("buy.max_price",), preprocessing_mode="scale_2x")

        self.assertTrue(report.success)
        self.assertEqual(ocr.calls, [("B02", 10, 10)])
        self.assertEqual(report.results[0].metadata["preprocessing"]["mode"], "scale_2x")

    def test_result_to_dict_is_stable(self) -> None:
        report = make_service(ocr=FakeOcrService({"B02": "140,000B"})).capture_targets(("buy.max_price",))

        data = report.to_dict()

        self.assertEqual(data["workflow"], "all")
        self.assertEqual(data["results"][0]["target_id"], "buy.max_price")
        self.assertEqual(data["results"][0]["region_bounds"], {"x": 1, "y": 1, "width": 5, "height": 5})
        self.assertEqual(data["results"][0]["metadata"]["capture_to_ocr_dry_run"], True)

    def test_source_safety_has_no_action_executor_popup_or_input_dependencies(self) -> None:
        source = Path("src/fc_auto/ocr/capture_to_ocr.py").read_text(encoding="utf-8")
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "PopupDetector",
            "popup_detector",
            "anti-cheat",
            "process injection",
            "packet",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
