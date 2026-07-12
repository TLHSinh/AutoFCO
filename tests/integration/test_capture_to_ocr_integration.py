from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.ocr.capture_to_ocr import CaptureToOcrDryRunService
from fc_auto.ocr.ocr_result import OcrResult


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class LargeFakeScreenCaptureService:
    def __init__(self) -> None:
        self.calls = 0

    def capture_full_screen(self) -> ImageFrame:
        self.calls += 1
        width = 2000
        height = 1200
        return ImageFrame(
            data=b"\x11\x22\x33\xff" * width * height,
            width=width,
            height=height,
            pixel_format="BGRA",
            metadata={"source": "integration_fake_capture"},
        )

    def capture_monitor(self, monitor_index: int) -> ImageFrame:
        return self.capture_full_screen()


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


class CaptureToOcrIntegrationTests(unittest.TestCase):
    def test_capture_to_ocr_uses_example_region_config_for_buy_workflow(self) -> None:
        capture = LargeFakeScreenCaptureService()
        service = CaptureToOcrDryRunService(
            screen_capture_service=capture,  # type: ignore[arg-type]
            ocr_service=RegionAwareFakeOcrService(),  # type: ignore[arg-type]
            selected_engine="fake",
            engine_status={"engine": "fake", "available": True, "message": "fake"},
        )

        report = service.capture_workflow("buy")

        self.assertTrue(report.success)
        self.assertEqual(capture.calls, 1)
        self.assertEqual([result.region_id for result in report.results], ["B02", "B03", "B08"])
        self.assertEqual(report.results[0].parsed_price, 140_000_000_000_000)

    def test_capture_to_ocr_uses_example_region_config_for_sell_workflow(self) -> None:
        service = CaptureToOcrDryRunService(
            screen_capture_service=LargeFakeScreenCaptureService(),  # type: ignore[arg-type]
            ocr_service=RegionAwareFakeOcrService(),  # type: ignore[arg-type]
            selected_engine="fake",
            engine_status={"engine": "fake", "available": True, "message": "fake"},
        )

        report = service.capture_workflow("sell")

        self.assertTrue(report.success)
        self.assertEqual([result.region_id for result in report.results], ["S02", "S03", "S08"])
        self.assertEqual(report.results[0].parsed_price, 114_000_000_000_000)

    def test_save_crops_with_example_regions_writes_to_temp_exports_only(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "exports" / "captures"
            service = CaptureToOcrDryRunService(
                screen_capture_service=LargeFakeScreenCaptureService(),  # type: ignore[arg-type]
                ocr_service=RegionAwareFakeOcrService(),  # type: ignore[arg-type]
                selected_engine="fake",
                engine_status={"engine": "fake", "available": True, "message": "fake"},
            )

            report = service.capture_targets(
                ("buy.max_price",),
                save_crops=True,
                crop_output_dir=output_dir,
            )

            crop_path = Path(report.results[0].crop_saved_path or "")
            self.assertTrue(crop_path.exists())
            self.assertTrue(crop_path.is_relative_to(output_dir))
            self.assertNotIn("assets", crop_path.parts)

    def test_source_safety_has_no_action_executor_popup_or_input_dependencies(self) -> None:
        sources = (
            Path("src/fc_auto/ocr/capture_to_ocr.py"),
            Path("scripts/check_capture_to_ocr.py"),
        )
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
        for path in sources:
            source = path.read_text(encoding="utf-8")
            for token in forbidden:
                with self.subTest(path=str(path), token=token):
                    self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
