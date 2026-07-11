from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.window.fixed_coordinate_profile import FixedCoordinateTransformer, WindowNormalizationProfile
from fc_auto.window.game_window import GameClientBounds, GameWindowCandidate, GameWindowError, GameWindowRect


def make_candidate() -> GameWindowCandidate:
    return GameWindowCandidate(
        hwnd=123,
        title="FC ONLINE",
        class_name="FIFAKC",
        process_id=444,
        process_name="fczf.exe",
        window_rect=GameWindowRect(left=0, top=26, right=1295, bottom=783),
        client_bounds=GameClientBounds(
            rect=GameWindowRect(left=0, top=0, right=1280, bottom=720),
            origin_x=7,
            origin_y=56,
        ),
        visible=True,
        minimized=False,
    )


class FixedCoordinateProfileTests(unittest.TestCase):
    def test_default_profile_serialization_is_stable(self) -> None:
        profile = WindowNormalizationProfile.fc_online_1280x720_fixed()

        data = profile.to_dict()

        self.assertEqual(data["profile_id"], "fc_online_1280x720_fixed")
        self.assertEqual(data["coordinate_space"], "game_client")
        self.assertEqual(data["desired_client_size"], {"width": 1280, "height": 720})
        self.assertEqual(data["desired_window_position"], {"left": 0, "top": 0})
        self.assertEqual(data["tolerance_px"], 5)

    def test_profile_rejects_invalid_client_size(self) -> None:
        with self.assertRaisesRegex(GameWindowError, "desired_client_width"):
            WindowNormalizationProfile(desired_client_width=0)

    def test_transformer_converts_local_point_using_client_origin(self) -> None:
        transformer = FixedCoordinateTransformer.from_candidate(make_candidate())

        self.assertEqual(transformer.point_to_screen(100, 200), {"x": 107, "y": 256})

    def test_transformer_converts_local_region_using_client_origin(self) -> None:
        transformer = FixedCoordinateTransformer(client_origin_x=7, client_origin_y=56)

        self.assertEqual(
            transformer.region_to_screen(10, 20, 30, 40),
            {"x": 17, "y": 76, "width": 30, "height": 40},
        )

    def test_transformer_serialization_is_stable(self) -> None:
        data = FixedCoordinateTransformer(7, 56).to_dict()

        self.assertEqual(data, {"coordinate_space": "game_client", "client_origin": {"x": 7, "y": 56}})

    def test_source_safety_has_no_out_of_scope_dependencies(self) -> None:
        source = Path("src/fc_auto/window/fixed_coordinate_profile.py").read_text(encoding="utf-8")
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "ScreenCaptureService",
            "mss",
            "packet",
            "inject",
            "hook",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
