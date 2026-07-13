from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.window.dpi_awareness import DpiAwarenessService


class DpiAwarenessTests(unittest.TestCase):
    def test_request_awareness_uses_injected_windows_requester(self) -> None:
        service = DpiAwarenessService(
            platform_name="win32",
            awareness_requester=lambda: (True, "fake_per_monitor_v2", "fake enabled"),
        )

        result = service.request_process_awareness()

        self.assertTrue(result.enabled)
        self.assertEqual(result.method, "fake_per_monitor_v2")
        self.assertEqual(result.to_dict()["message"], "fake enabled")

    def test_dpi_scale_estimates_physical_1920x1080_from_logical_1280x720(self) -> None:
        service = DpiAwarenessService(platform_name="win32", dpi_reader=lambda hwnd: 144)

        result = service.inspect_window(
            hwnd=123,
            client_width=1280,
            client_height=720,
            origin_x=6,
            origin_y=30,
            coordinate_mode="physical",
            expected_width=1920,
            expected_height=1080,
            physical_capture_compatible=True,
        )

        self.assertEqual(result.dpi_scale, 1.5)
        self.assertEqual(result.estimated_physical_client_size, {"width": 1920, "height": 1080})
        self.assertEqual(result.estimated_physical_client_origin, {"x": 9, "y": 45})
        self.assertEqual(result.geometry_space, "logical_pixels")
        self.assertTrue(result.dpi_virtualized)
        self.assertTrue(result.profile_size_matches)
        self.assertIn("estimated physical client size is 1920x1080", result.warning or "")

    def test_physical_geometry_is_used_without_scaling_when_raw_size_matches(self) -> None:
        service = DpiAwarenessService(platform_name="win32", dpi_reader=lambda hwnd: 144)

        result = service.inspect_window(
            hwnd=123,
            client_width=1920,
            client_height=1080,
            origin_x=10,
            origin_y=45,
            coordinate_mode="physical",
            expected_width=1920,
            expected_height=1080,
        )

        self.assertEqual(result.geometry_space, "physical_pixels")
        self.assertEqual(result.effective_client_size, {"width": 1920, "height": 1080})
        self.assertEqual(result.effective_client_origin, {"x": 10, "y": 45})
        self.assertEqual(result.estimated_physical_client_size, {"width": 1920, "height": 1080})
        self.assertEqual(result.estimated_physical_client_origin, {"x": 10, "y": 45})

    def test_source_safety_uses_only_ordinary_dpi_apis(self) -> None:
        source = Path("src/fc_auto/window/dpi_awareness.py").read_text(encoding="utf-8")
        for token in ("ActionExecutor", "pyautogui", "pynput", "OpenProcess", "WriteProcessMemory", "packet"):
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
