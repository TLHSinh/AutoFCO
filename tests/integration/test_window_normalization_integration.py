from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.window.fixed_coordinate_profile import FixedCoordinateTransformer, WindowNormalizationProfile
from fc_auto.window.game_window import GameClientBounds, GameWindowCandidate, GameWindowRect
from fc_auto.window.window_normalizer import WindowNormalizer


def make_candidate(
    *,
    hwnd: int = 3016886,
    left: int = 0,
    top: int = 26,
    origin_x: int = 7,
    origin_y: int = 56,
    client_width: int = 1280,
    client_height: int = 720,
) -> GameWindowCandidate:
    return GameWindowCandidate(
        hwnd=hwnd,
        title="FC ONLINE",
        class_name="FIFAKC",
        process_id=4242,
        process_name="fczf.exe",
        window_rect=GameWindowRect(
            left=left,
            top=top,
            right=left + client_width + 15,
            bottom=top + client_height + 37,
        ),
        client_bounds=GameClientBounds(
            rect=GameWindowRect(left=0, top=0, right=client_width, bottom=client_height),
            origin_x=origin_x,
            origin_y=origin_y,
        ),
        visible=True,
        minimized=False,
    )


class FakeProvider:
    def __init__(self) -> None:
        self.before = make_candidate()
        self.after = make_candidate(left=0, top=0, origin_x=7, origin_y=30)
        self.move_resize_calls: list[dict[str, int]] = []

    def enumerate_windows(self, *, include_hidden: bool = False):
        return (self.before,)

    def get_window(self, hwnd: int):
        if hwnd == self.after.hwnd:
            return self.after
        return None

    def move_resize_window(self, hwnd: int, left: int, top: int, width: int, height: int) -> bool:
        self.move_resize_calls.append(
            {"hwnd": hwnd, "left": left, "top": top, "width": width, "height": height}
        )
        return True


class WindowNormalizationIntegrationTests(unittest.TestCase):
    def test_window_normalization_uses_finder_provider_and_profile(self) -> None:
        provider = FakeProvider()
        profile = WindowNormalizationProfile.fc_online_1280x720_fixed()

        result = WindowNormalizer(provider).normalize(profile=profile)

        self.assertTrue(result.ready)
        self.assertEqual(result.status, "ready")
        self.assertEqual(provider.move_resize_calls[0]["left"], 0)
        self.assertEqual(provider.move_resize_calls[0]["top"], 0)
        self.assertEqual(provider.move_resize_calls[0]["width"], 1295)
        self.assertEqual(provider.move_resize_calls[0]["height"], 757)
        transformer = FixedCoordinateTransformer.from_candidate(result.after.candidate)
        self.assertEqual(transformer.point_to_screen(10, 20), {"x": 17, "y": 50})

    def test_source_safety_confirms_no_capture_or_automation_dependencies(self) -> None:
        source_paths = [
            Path("src/fc_auto/window/fixed_coordinate_profile.py"),
            Path("src/fc_auto/window/window_normalizer.py"),
            Path("scripts/check_game_window.py"),
        ]
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "ScreenCaptureService",
            "mss",
            "packet",
            "ReadProcessMemory",
            "CreateRemoteThread",
        )
        for path in source_paths:
            source = path.read_text(encoding="utf-8")
            for token in forbidden:
                with self.subTest(path=path, token=token):
                    self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
