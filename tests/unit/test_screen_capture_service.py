from __future__ import annotations

import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.capture.screen_capture_service import ScreenCaptureError, ScreenCaptureService


class FakeScreenshot:
    def __init__(self, width: int, height: int, data: bytes = b"abcd") -> None:
        self.width = width
        self.height = height
        self.bgra = data


class FakeBackend:
    def __init__(self) -> None:
        self.monitors = [
            {"left": 0, "top": 0, "width": 200, "height": 100},
            {"left": 0, "top": 0, "width": 100, "height": 50},
            {"left": 100, "top": 0, "width": 100, "height": 50},
        ]
        self.grabbed_monitors: list[dict[str, int]] = []

    def __enter__(self) -> "FakeBackend":
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        return None

    def grab(self, monitor: dict[str, int]) -> FakeScreenshot:
        self.grabbed_monitors.append(monitor)
        return FakeScreenshot(width=monitor["width"], height=monitor["height"])


class FailingBackend(FakeBackend):
    def grab(self, monitor: dict[str, int]) -> FakeScreenshot:
        raise RuntimeError("capture failed")


class InvalidScreenshotBackend(FakeBackend):
    def grab(self, monitor: dict[str, int]) -> object:
        return object()


class ScreenCaptureServiceTests(unittest.TestCase):
    def test_image_frame_validates_dimensions(self) -> None:
        with self.assertRaises(ValueError):
            ImageFrame(data=b"data", width=0, height=1)

    def test_list_monitors_returns_copied_monitor_metadata(self) -> None:
        backend = FakeBackend()
        service = ScreenCaptureService(lambda: backend)

        monitors = service.list_monitors()
        monitors[0]["width"] = 999

        self.assertEqual(backend.monitors[0]["width"], 200)
        self.assertEqual(len(monitors), 3)

    def test_capture_full_screen_returns_image_frame(self) -> None:
        backend = FakeBackend()
        service = ScreenCaptureService(lambda: backend)

        frame = service.capture_full_screen()

        self.assertEqual(frame.width, 200)
        self.assertEqual(frame.height, 100)
        self.assertEqual(frame.data, b"abcd")
        self.assertEqual(frame.pixel_format, "BGRA")
        self.assertEqual(frame.metadata["source"], "full_screen")
        self.assertEqual(frame.metadata["monitor_index"], 0)
        self.assertEqual(backend.grabbed_monitors[0]["width"], 200)

    def test_capture_selected_monitor_returns_image_frame(self) -> None:
        backend = FakeBackend()
        service = ScreenCaptureService(lambda: backend)

        frame = service.capture_monitor(2)

        self.assertEqual(frame.width, 100)
        self.assertEqual(frame.height, 50)
        self.assertEqual(frame.metadata["source"], "monitor")
        self.assertEqual(frame.metadata["monitor_index"], 2)
        self.assertEqual(frame.metadata["monitor"]["left"], 100)

    def test_capture_monitor_rejects_zero_index(self) -> None:
        service = ScreenCaptureService(lambda: FakeBackend())

        with self.assertRaises(ValueError):
            service.capture_monitor(0)

    def test_capture_monitor_rejects_missing_monitor(self) -> None:
        service = ScreenCaptureService(lambda: FakeBackend())

        with self.assertRaises(ScreenCaptureError):
            service.capture_monitor(9)

    def test_backend_capture_failure_is_explicit(self) -> None:
        service = ScreenCaptureService(lambda: FailingBackend())

        with self.assertRaises(ScreenCaptureError):
            service.capture_full_screen()

    def test_invalid_backend_screenshot_is_explicit(self) -> None:
        service = ScreenCaptureService(lambda: InvalidScreenshotBackend())

        with self.assertRaises(ScreenCaptureError):
            service.capture_full_screen()


if __name__ == "__main__":
    unittest.main()
