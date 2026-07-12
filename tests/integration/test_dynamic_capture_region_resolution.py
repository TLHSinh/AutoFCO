from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.capture.dynamic_region_resolver import DynamicRegionResolver, LiveAnchor
from fc_auto.capture.image_frame import ImageFrame
from fc_auto.ocr.capture_to_ocr import CaptureToOcrDryRunService
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.safety.region_config_loader import RegionConfigLoader


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REGION_CONFIG = PROJECT_ROOT / "configs" / "regions" / "fc_online_regions.example.yaml"


def make_frame(width: int = 3000, height: int = 2000) -> ImageFrame:
    return ImageFrame(
        data=b"\x00\x00\x00\xff" * width * height,
        width=width,
        height=height,
        pixel_format="BGRA",
        metadata={"source": "fake_dynamic_capture"},
    )


class FakeScreenCaptureService:
    def __init__(self) -> None:
        self.calls = 0

    def capture_full_screen(self) -> ImageFrame:
        self.calls += 1
        return make_frame()

    def capture_monitor(self, monitor_index: int) -> ImageFrame:
        self.calls += 1
        return make_frame()


class FakeOcrService:
    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        text_by_region = {
            "B02": "140,000B",
            "B03": "150,000B",
            "B08": "150,000B qty 1",
            "S02": "114,000B",
            "S03": "110,000B",
            "S08": "110,000B qty 1",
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


class DynamicCaptureRegionResolutionIntegrationTests(unittest.TestCase):
    def test_project_buy_regions_resolve_from_moved_scaled_parent_and_feed_capture_to_ocr(self) -> None:
        regions = RegionConfigLoader().load_from_path(REGION_CONFIG)
        resolver = DynamicRegionResolver(regions)
        live_parent = LiveAnchor("B01", x=300, y=240, width=1600, height=900, source="manual")

        dynamic_report = resolver.resolve_workflow("buy", live_parent)
        resolved_regions = dynamic_report.resolved_safe_regions()
        service = CaptureToOcrDryRunService(
            screen_capture_service=FakeScreenCaptureService(),  # type: ignore[arg-type]
            ocr_service=FakeOcrService(),  # type: ignore[arg-type]
            region_config_path=REGION_CONFIG,
            selected_engine="fake",
            engine_status={"engine": "fake", "available": True, "message": "fake"},
        )

        report = service.capture_targets(("buy.max_price",), workflow="buy", resolved_regions=resolved_regions)

        self.assertTrue(report.success)
        self.assertTrue(report.metadata["dynamic_regions"])
        self.assertEqual(report.results[0].region_id, "B02")
        self.assertEqual(report.results[0].region_bounds["x"], resolved_regions["B02"].x)
        self.assertNotEqual(report.results[0].region_bounds["x"], regions["B02"].x)

    def test_project_sell_regions_resolve_from_moved_scaled_parent(self) -> None:
        regions = RegionConfigLoader().load_from_path(REGION_CONFIG)
        resolver = DynamicRegionResolver(regions)
        live_parent = LiveAnchor("S01", x=420, y=260, width=1600, height=900, source="manual")

        dynamic_report = resolver.resolve_workflow("sell", live_parent)

        self.assertEqual(set(dynamic_report.resolved_safe_regions()), {"S02", "S03", "S08"})
        self.assertNotEqual(dynamic_report.resolved_safe_regions()["S02"].x, regions["S02"].x)


if __name__ == "__main__":
    unittest.main()
