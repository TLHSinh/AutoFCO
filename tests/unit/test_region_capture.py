from __future__ import annotations

from datetime import datetime, timezone
import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.capture.region_capture import RegionCaptureError, RegionCaptureService
from fc_auto.domain.value_objects import Region


class FakeScreenCaptureService:
    def __init__(self, frame: ImageFrame) -> None:
        self.frame = frame
        self.captured_monitor_index: int | None = None

    def capture_full_screen(self) -> ImageFrame:
        self.captured_monitor_index = None
        return self.frame

    def capture_monitor(self, monitor_index: int) -> ImageFrame:
        self.captured_monitor_index = monitor_index
        return self.frame


def make_frame() -> ImageFrame:
    width = 4
    height = 3
    data = bytes(range(width * height * 4))
    return ImageFrame(
        data=data,
        width=width,
        height=height,
        timestamp=datetime(2026, 7, 8, 10, 0, tzinfo=timezone.utc),
        pixel_format="BGRA",
        metadata={"source": "unit_test", "nested": {"keep": True}},
    )


class RegionCaptureServiceTests(unittest.TestCase):
    def test_crop_valid_region_from_mock_frame(self) -> None:
        frame = make_frame()
        service = RegionCaptureService()

        cropped = service.crop_frame(frame, Region(name="center", x=1, y=1, width=2, height=1))

        self.assertEqual(cropped.width, 2)
        self.assertEqual(cropped.height, 1)
        self.assertEqual(cropped.data, frame.data[20:28])
        self.assertEqual(cropped.timestamp, frame.timestamp)

    def test_cropped_frame_metadata_contains_region_name_and_coordinates(self) -> None:
        cropped = RegionCaptureService().crop_frame(
            make_frame(),
            {"name": "max_price", "x": 1, "y": 0, "width": 2, "height": 2},
        )

        self.assertEqual(cropped.metadata["region"]["name"], "max_price")
        self.assertEqual(cropped.metadata["region"]["x"], 1)
        self.assertEqual(cropped.metadata["region"]["y"], 0)
        self.assertEqual(cropped.metadata["region"]["width"], 2)
        self.assertEqual(cropped.metadata["region"]["height"], 2)
        self.assertEqual(cropped.metadata["source_frame"]["width"], 4)
        self.assertEqual(cropped.metadata["source_frame"]["height"], 3)

    def test_invalid_negative_x_or_y_is_rejected(self) -> None:
        with self.assertRaises(RegionCaptureError):
            RegionCaptureService().crop_frame(
                make_frame(),
                {"name": "bad", "x": -1, "y": 0, "width": 1, "height": 1},
            )

        with self.assertRaises(RegionCaptureError):
            RegionCaptureService().crop_frame(
                make_frame(),
                {"name": "bad", "x": 0, "y": -1, "width": 1, "height": 1},
            )

    def test_invalid_zero_width_or_height_is_rejected(self) -> None:
        with self.assertRaises(RegionCaptureError):
            RegionCaptureService().crop_frame(
                make_frame(),
                {"name": "bad", "x": 0, "y": 0, "width": 0, "height": 1},
            )

        with self.assertRaises(RegionCaptureError):
            RegionCaptureService().crop_frame(
                make_frame(),
                {"name": "bad", "x": 0, "y": 0, "width": 1, "height": 0},
            )

    def test_region_exceeding_source_frame_width_is_rejected(self) -> None:
        with self.assertRaises(RegionCaptureError):
            RegionCaptureService().crop_frame(
                make_frame(),
                {"name": "wide", "x": 3, "y": 0, "width": 2, "height": 1},
            )

    def test_region_exceeding_source_frame_height_is_rejected(self) -> None:
        with self.assertRaises(RegionCaptureError):
            RegionCaptureService().crop_frame(
                make_frame(),
                {"name": "tall", "x": 0, "y": 2, "width": 1, "height": 2},
            )

    def test_source_metadata_is_copied_not_mutated(self) -> None:
        frame = make_frame()
        original_metadata = dict(frame.metadata)

        cropped = RegionCaptureService().crop_frame(
            frame,
            {"name": "safe", "x": 0, "y": 0, "width": 1, "height": 1},
        )
        cropped.metadata["source"] = "changed"
        cropped.metadata["source_frame"]["metadata"]["source"] = "changed_nested"

        self.assertEqual(frame.metadata, original_metadata)
        self.assertEqual(frame.metadata["source"], "unit_test")

    def test_capture_region_from_screen_uses_injected_screen_capture_service(self) -> None:
        fake_capture = FakeScreenCaptureService(make_frame())
        service = RegionCaptureService(screen_capture_service=fake_capture)  # type: ignore[arg-type]

        cropped = service.capture_region_from_screen(
            {"name": "monitor_region", "x": 0, "y": 0, "width": 2, "height": 2},
            monitor_index=1,
        )

        self.assertEqual(fake_capture.captured_monitor_index, 1)
        self.assertEqual(cropped.width, 2)
        self.assertEqual(cropped.height, 2)
        self.assertEqual(cropped.metadata["region"]["name"], "monitor_region")

    def test_capture_region_from_screen_wraps_capture_failures(self) -> None:
        class FailingCaptureService:
            def capture_full_screen(self) -> ImageFrame:
                raise RuntimeError("capture failed")

        service = RegionCaptureService(screen_capture_service=FailingCaptureService())  # type: ignore[arg-type]

        with self.assertRaises(RegionCaptureError):
            service.capture_region_from_screen({"name": "any", "x": 0, "y": 0, "width": 1, "height": 1})


if __name__ == "__main__":
    unittest.main()
