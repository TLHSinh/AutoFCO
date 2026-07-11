from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from fc_auto.window.game_window import (
    GameClientBounds,
    GameWindowCandidate,
    GameWindowRect,
    GameWindowSearchResult,
)
from fc_auto.window.window_normalizer import WindowGeometrySnapshot, WindowNormalizationResult


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_script():
    script_path = PROJECT_ROOT / "scripts" / "check_game_window.py"
    spec = importlib.util.spec_from_file_location("check_game_window", script_path)
    if spec is None or spec.loader is None:
        raise AssertionError("Could not import check_game_window.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_candidate(hwnd: int = 123456, title: str = "FC ONLINE") -> GameWindowCandidate:
    return GameWindowCandidate(
        hwnd=hwnd,
        title=title,
        class_name="FakeClass",
        process_id=2222,
        process_name="fc_online.exe",
        window_rect=GameWindowRect(left=1, top=2, right=1281, bottom=722),
        client_bounds=GameClientBounds(
            rect=GameWindowRect(left=0, top=0, right=1280, bottom=720),
            origin_x=4,
            origin_y=32,
        ),
        visible=True,
        minimized=False,
    )


class FakeGameWindowFinder:
    instances: list["FakeGameWindowFinder"] = []

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        FakeGameWindowFinder.instances.append(self)

    def list_windows(self, *, include_hidden: bool = False):
        self.calls.append({"method": "list_windows", "include_hidden": include_hidden})
        return (make_candidate(),)

    def find(self, query):
        self.calls.append({"method": "find", "query": query})
        candidate = make_candidate()
        return GameWindowSearchResult(
            query=query,
            candidates=(candidate,),
            selected=candidate,
            status="found",
            message="fake found",
            metadata={"client_area_coordinates": True},
        )


class FakeWindowNormalizer:
    instances: list["FakeWindowNormalizer"] = []

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        FakeWindowNormalizer.instances.append(self)

    def normalize(self, query, profile):
        self.calls.append({"query": query, "profile": profile})
        before = WindowGeometrySnapshot.from_candidate(make_candidate())
        after = WindowGeometrySnapshot.from_candidate(
            make_candidate(hwnd=123456, title="FC ONLINE")
        )
        return WindowNormalizationResult(
            profile=profile,
            status="ready",
            ready=True,
            message="fake normalized",
            before=before,
            after=after,
            requested_outer_width=1295,
            requested_outer_height=757,
            moved_resized=True,
            candidates=(after.candidate,),
        )


class ExplodingWindowNormalizer:
    def __init__(self) -> None:
        raise AssertionError("Normalizer should only be constructed in explicit normalize mode.")


class ExplodingGameWindowFinder:
    def __init__(self) -> None:
        raise AssertionError("Finder should not be constructed in default guidance mode.")


class CheckGameWindowScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeGameWindowFinder.instances = []
        FakeWindowNormalizer.instances = []

    def test_default_cli_mode_does_not_construct_finder(self) -> None:
        script = load_script()
        script.GameWindowFinder = ExplodingGameWindowFinder
        script.WindowNormalizer = ExplodingWindowNormalizer
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main([])

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("No window enumeration was requested", text)
        self.assertIn("--find-window", text)

    def test_dry_run_info_does_not_construct_finder(self) -> None:
        script = load_script()
        script.GameWindowFinder = ExplodingGameWindowFinder
        script.WindowNormalizer = ExplodingWindowNormalizer
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--dry-run-info"])

        self.assertEqual(exit_code, 0)
        self.assertIn("Client-area coordinates", output.getvalue())

    def test_find_window_works_with_fake_finder(self) -> None:
        script = load_script()
        script.GameWindowFinder = FakeGameWindowFinder
        script.WindowNormalizer = ExplodingWindowNormalizer
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--find-window", "--title-contains", "FC ONLINE"])

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Status: FOUND", text)
        self.assertIn("hwnd: 123456", text)
        self.assertEqual(FakeGameWindowFinder.instances[0].calls[0]["method"], "find")
        self.assertEqual(FakeWindowNormalizer.instances, [])

    def test_list_windows_works_with_fake_finder(self) -> None:
        script = load_script()
        script.GameWindowFinder = FakeGameWindowFinder
        script.WindowNormalizer = ExplodingWindowNormalizer
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--list-windows"])

        self.assertEqual(exit_code, 0)
        self.assertIn("Windows: 1", output.getvalue())
        self.assertIn("FC ONLINE", output.getvalue())

    def test_output_json_is_written_only_when_requested(self) -> None:
        script = load_script()
        script.GameWindowFinder = FakeGameWindowFinder
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "game_window.json"
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(["--find-window", "--output-json", str(output_path)])

            self.assertEqual(exit_code, 0)
            self.assertTrue(output_path.exists())
            data = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(data["search_result"]["status"], "found")

    def test_normalize_window_works_only_with_explicit_flag(self) -> None:
        script = load_script()
        script.GameWindowFinder = ExplodingGameWindowFinder
        script.WindowNormalizer = FakeWindowNormalizer
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(
                [
                    "--normalize-window",
                    "--title-contains",
                    "FC ONLINE",
                    "--desired-client-width",
                    "1280",
                    "--desired-client-height",
                    "720",
                    "--desired-window-left",
                    "0",
                    "--desired-window-top",
                    "0",
                    "--tolerance-px",
                    "5",
                ]
            )

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Mode: fixed-window normalization", text)
        self.assertIn("Status: READY", text)
        self.assertIn("Ready: true", text)
        self.assertEqual(len(FakeWindowNormalizer.instances), 1)
        profile = FakeWindowNormalizer.instances[0].calls[0]["profile"]
        self.assertEqual(profile.desired_client_width, 1280)
        self.assertEqual(profile.desired_client_height, 720)

    def test_source_safety_has_no_real_automation_dependencies(self) -> None:
        source = Path("scripts/check_game_window.py").read_text(encoding="utf-8")
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "ScreenCaptureService",
            "mss",
            "packet",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
