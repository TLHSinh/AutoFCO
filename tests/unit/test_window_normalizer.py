from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.window.fixed_coordinate_profile import WindowNormalizationProfile
from fc_auto.window.game_window import (
    GameClientBounds,
    GameWindowCandidate,
    GameWindowRect,
    GameWindowSearchQuery,
)
from fc_auto.window.window_normalizer import WindowGeometrySnapshot, WindowNormalizer


def make_candidate(
    *,
    hwnd: int = 100,
    title: str = "FC ONLINE",
    left: int = 0,
    top: int = 26,
    client_origin_x: int = 7,
    client_origin_y: int = 56,
    client_width: int = 1280,
    client_height: int = 720,
    non_client_width: int = 15,
    non_client_height: int = 37,
    visible: bool = True,
    minimized: bool | None = False,
) -> GameWindowCandidate:
    return GameWindowCandidate(
        hwnd=hwnd,
        title=title,
        class_name="FIFAKC",
        process_id=2222,
        process_name="fczf.exe",
        window_rect=GameWindowRect(
            left=left,
            top=top,
            right=left + client_width + non_client_width,
            bottom=top + client_height + non_client_height,
        ),
        client_bounds=GameClientBounds(
            rect=GameWindowRect(left=0, top=0, right=client_width, bottom=client_height),
            origin_x=client_origin_x,
            origin_y=client_origin_y,
        ),
        visible=visible,
        minimized=minimized,
    )


class FakeNormalizationProvider:
    def __init__(self, windows: list[GameWindowCandidate], after: GameWindowCandidate | None = None) -> None:
        self.windows = tuple(windows)
        self.after = after
        self.enumerate_calls: list[dict[str, bool]] = []
        self.get_calls: list[int] = []
        self.move_resize_calls: list[dict[str, int]] = []

    def enumerate_windows(self, *, include_hidden: bool = False):
        self.enumerate_calls.append({"include_hidden": include_hidden})
        if include_hidden:
            return self.windows
        return tuple(window for window in self.windows if window.visible)

    def get_window(self, hwnd: int):
        self.get_calls.append(hwnd)
        if self.after is not None and self.after.hwnd == hwnd:
            return self.after
        for window in self.windows:
            if window.hwnd == hwnd:
                return window
        return None

    def move_resize_window(self, hwnd: int, left: int, top: int, width: int, height: int) -> bool:
        self.move_resize_calls.append(
            {"hwnd": hwnd, "left": left, "top": top, "width": width, "height": height}
        )
        return True


class WindowNormalizerTests(unittest.TestCase):
    def test_geometry_snapshot_computes_non_client_and_client_offsets(self) -> None:
        snapshot = WindowGeometrySnapshot.from_candidate(make_candidate())

        self.assertEqual(snapshot.non_client_width, 15)
        self.assertEqual(snapshot.non_client_height, 37)
        self.assertEqual(snapshot.client_offset_x, 7)
        self.assertEqual(snapshot.client_offset_y, 30)

    def test_no_window_found_returns_not_ready_without_move_resize(self) -> None:
        provider = FakeNormalizationProvider([make_candidate(title="Calculator")])
        normalizer = WindowNormalizer(provider)

        result = normalizer.normalize(GameWindowSearchQuery(title_contains=("FC ONLINE",)))

        self.assertEqual(result.status, "not_found")
        self.assertFalse(result.ready)
        self.assertEqual(provider.move_resize_calls, [])

    def test_multiple_matching_windows_return_ambiguous_without_move_resize(self) -> None:
        provider = FakeNormalizationProvider([make_candidate(hwnd=1), make_candidate(hwnd=2)])
        normalizer = WindowNormalizer(provider)

        result = normalizer.normalize()

        self.assertEqual(result.status, "ambiguous")
        self.assertFalse(result.ready)
        self.assertEqual(provider.move_resize_calls, [])

    def test_minimized_window_returns_not_ready_without_restore_or_move_resize(self) -> None:
        provider = FakeNormalizationProvider([make_candidate(minimized=True)])
        normalizer = WindowNormalizer(provider)

        result = normalizer.normalize()

        self.assertEqual(result.status, "not_ready")
        self.assertFalse(result.ready)
        self.assertIn("minimized", result.message)
        self.assertEqual(provider.move_resize_calls, [])

    def test_normalization_computes_desired_outer_size_from_non_client_size(self) -> None:
        before = make_candidate(non_client_width=15, non_client_height=37)
        after = make_candidate(left=0, top=0, client_origin_x=7, client_origin_y=30)
        provider = FakeNormalizationProvider([before], after=after)
        profile = WindowNormalizationProfile(desired_client_width=1280, desired_client_height=720)

        result = WindowNormalizer(provider).normalize(profile=profile)

        self.assertEqual(result.requested_outer_width, 1295)
        self.assertEqual(result.requested_outer_height, 757)
        self.assertEqual(provider.move_resize_calls[0]["width"], 1295)
        self.assertEqual(provider.move_resize_calls[0]["height"], 757)

    def test_normalization_moves_resizes_exactly_one_window_and_rereads_it(self) -> None:
        before = make_candidate()
        after = make_candidate(left=0, top=0, client_origin_x=7, client_origin_y=30)
        provider = FakeNormalizationProvider([before], after=after)

        result = WindowNormalizer(provider).normalize()

        self.assertTrue(result.moved_resized)
        self.assertEqual(provider.move_resize_calls[0]["hwnd"], 100)
        self.assertEqual(provider.get_calls, [100])
        self.assertTrue(result.ready)

    def test_client_size_within_tolerance_returns_ready(self) -> None:
        before = make_candidate()
        after = make_candidate(client_width=1277, client_height=724)
        provider = FakeNormalizationProvider([before], after=after)
        profile = WindowNormalizationProfile(tolerance_px=5)

        result = WindowNormalizer(provider).normalize(profile=profile)

        self.assertEqual(result.status, "ready")
        self.assertTrue(result.ready)

    def test_client_size_outside_tolerance_returns_not_ready(self) -> None:
        before = make_candidate()
        after = make_candidate(client_width=1270, client_height=720)
        provider = FakeNormalizationProvider([before], after=after)
        profile = WindowNormalizationProfile(tolerance_px=5)

        result = WindowNormalizer(provider).normalize(profile=profile)

        self.assertEqual(result.status, "not_ready")
        self.assertFalse(result.ready)
        self.assertIn("outside tolerance", result.message)

    def test_result_serialization_is_stable(self) -> None:
        before = make_candidate()
        after = make_candidate(left=0, top=0, client_origin_x=7, client_origin_y=30)
        provider = FakeNormalizationProvider([before], after=after)

        data = WindowNormalizer(provider).normalize().to_dict()

        self.assertEqual(data["status"], "ready")
        self.assertTrue(data["ready"])
        self.assertEqual(data["requested_outer_size"], {"width": 1295, "height": 757})
        self.assertEqual(data["before"]["client_offset"], {"x": 7, "y": 30})
        self.assertEqual(data["after"]["client_size"], {"width": 1280, "height": 720})

    def test_source_safety_has_no_out_of_scope_dependencies(self) -> None:
        source = Path("src/fc_auto/window/window_normalizer.py").read_text(encoding="utf-8")
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "ScreenCaptureService",
            "mss",
            "packet",
            "OpenProcess",
            "inject",
            "hook",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
