from __future__ import annotations

from contextlib import redirect_stdout
from dataclasses import dataclass
from io import StringIO
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.window.game_window import GameClientBounds, GameWindowCandidate, GameWindowRect
from fc_auto.window.fixed_coordinate_profile import FixedCoordinateProfile


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROFILE_PATH = PROJECT_ROOT / "configs" / "fixed_profiles" / "fc_online_1920x1080_physical.fixed.json"


def load_script():
    script_path = PROJECT_ROOT / "scripts" / "capture_fixed_profile_regions.py"
    spec = importlib.util.spec_from_file_location("capture_fixed_profile_regions", script_path)
    if spec is None or spec.loader is None:
        raise AssertionError("Could not import capture_fixed_profile_regions.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_candidate() -> GameWindowCandidate:
    return GameWindowCandidate(
        hwnd=100,
        title="FC ONLINE",
        class_name="FIFAKC",
        process_id=2222,
        process_name="fczf.exe",
        window_rect=GameWindowRect(left=0, top=0, right=1935, bottom=1117),
        client_bounds=GameClientBounds(
            rect=GameWindowRect(left=0, top=0, right=1920, bottom=1080),
            origin_x=7,
            origin_y=30,
        ),
        visible=True,
        minimized=False,
    )


def make_frame() -> ImageFrame:
    width = 2200
    height = 1300
    return ImageFrame(
        data=b"\x10\x20\x30\xff" * width * height,
        width=width,
        height=height,
        pixel_format="BGRA",
        metadata={"monitor": {"left": 0, "top": 0, "width": width, "height": height}},
    )


class FakeSearchResult:
    is_found = True
    selected = make_candidate()
    message = "found"


class FakeFinder:
    def find(self, query):  # type: ignore[no-untyped-def]
        self.query = query
        return FakeSearchResult()


class FakeScreenCaptureService:
    calls = 0

    def capture_full_screen(self) -> ImageFrame:
        FakeScreenCaptureService.calls += 1
        return make_frame()


class ExplodingScreenCaptureService:
    def __init__(self) -> None:
        raise AssertionError("Screen capture should not be constructed in safe default mode.")


class CaptureFixedProfileRegionsScriptTests(unittest.TestCase):
    def test_default_mode_does_not_capture(self) -> None:
        script = load_script()
        script.ScreenCaptureService = ExplodingScreenCaptureService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main([])

        self.assertEqual(exit_code, 0)
        self.assertIn("No capture was requested", output.getvalue())
        self.assertIn("never clicks", output.getvalue())

    def test_resolve_targets_accepts_groups_and_deduplicates(self) -> None:
        script = load_script()
        profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)

        targets = script.resolve_targets(profile, "favorite,buy,buy.max_price")

        self.assertIn("favorite.player_row_03", targets)
        self.assertIn("buy.max_price", targets)
        self.assertEqual(targets.count("buy.max_price"), 1)

    def test_output_path_rejects_protected_directories(self) -> None:
        script = load_script()

        with self.assertRaisesRegex(ValueError, "must not target"):
            script.safe_project_output_root(PROJECT_ROOT / "assets" / "diagnostics")
        with self.assertRaisesRegex(ValueError, "inside the project"):
            script.safe_project_output_root(Path(tempfile.gettempdir()) / "fc-auto-outside")

    def test_capture_report_writes_overlay_crops_and_json_without_clicking(self) -> None:
        script = load_script()
        script.GameWindowFinder = FakeFinder
        script.ScreenCaptureService = FakeScreenCaptureService
        FakeScreenCaptureService.calls = 0
        profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)

        with tempfile.TemporaryDirectory(dir=PROJECT_ROOT / "exports") as temp_dir:
            output_dir = Path(temp_dir) / "run"
            report = script.capture_fixed_profile_regions(
                profile=profile,
                targets=("buy.max_price", "buy.confirm_button"),
                title_contains="FC ONLINE",
                coordinate_mode="physical",
                output_dir=output_dir,
                draw_clicks=True,
                draw_regions=True,
                save_crops=True,
                save_json=True,
            )

            self.assertEqual(FakeScreenCaptureService.calls, 1)
            self.assertTrue((output_dir / "buy_full.png").exists())
            self.assertTrue((output_dir / "buy_overlay.png").exists())
            self.assertTrue((output_dir / "crops" / "buy.max_price.png").exists())
            data = json.loads((output_dir / "report.json").read_text(encoding="utf-8"))
            self.assertTrue(data["safety"]["no_clicks"])
            self.assertTrue(data["safety"]["no_typing"])
            max_price = next(item for item in report["targets"] if item["target_id"] == "buy.max_price")
            self.assertEqual(max_price["region"]["local"], {"x": 1350, "y": 435, "width": 200, "height": 30})
            self.assertEqual(max_price["region"]["screen"], {"x": 1357, "y": 465, "width": 200, "height": 30})
            confirm = next(item for item in report["targets"] if item["target_id"] == "buy.confirm_button")
            self.assertTrue(confirm["click"]["inside_declared_bbox_or_region"])

    def test_source_safety_has_no_input_or_submit_dependencies(self) -> None:
        source = (PROJECT_ROOT / "scripts" / "capture_fixed_profile_regions.py").read_text(encoding="utf-8")
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "OpenProcess",
            "SetForegroundWindow",
            "packet",
            "inject",
            "hook",
            "anti-cheat",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
