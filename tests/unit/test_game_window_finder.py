from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.window.game_window import (
    GameClientBounds,
    GameWindowCandidate,
    GameWindowRect,
    GameWindowSearchQuery,
)
from fc_auto.window.game_window_finder import FakeWindowProvider, GameWindowFinder


def make_candidate(
    *,
    hwnd: int = 100,
    title: str = "FC ONLINE",
    visible: bool = True,
    minimized: bool | None = False,
) -> GameWindowCandidate:
    return GameWindowCandidate(
        hwnd=hwnd,
        title=title,
        class_name="FakeWindowClass",
        process_id=1234,
        process_name="fc_online.exe",
        window_rect=GameWindowRect(left=10, top=20, right=1290, bottom=760),
        client_bounds=GameClientBounds(
            rect=GameWindowRect(left=0, top=0, right=1280, bottom=720),
            origin_x=14,
            origin_y=51,
        ),
        visible=visible,
        minimized=minimized,
        metadata={"fixture": True},
    )


class GameWindowFinderTests(unittest.TestCase):
    def test_finds_exact_title_fc_online_with_fake_provider(self) -> None:
        finder = GameWindowFinder(FakeWindowProvider([make_candidate()]))

        result = finder.find(GameWindowSearchQuery(title_contains=("FC ONLINE",)))

        self.assertEqual(result.status, "found")
        self.assertEqual(result.selected.title, "FC ONLINE")

    def test_finds_title_case_insensitively(self) -> None:
        finder = GameWindowFinder(FakeWindowProvider([make_candidate(title="fc online")]))

        result = finder.find(GameWindowSearchQuery(title_contains=("FC ONLINE",)))

        self.assertTrue(result.is_found)

    def test_finds_title_using_substring_matching(self) -> None:
        finder = GameWindowFinder(FakeWindowProvider([make_candidate(title="Nexon - FC ONLINE - Windowed")]))

        result = finder.find(GameWindowSearchQuery(title_contains=("FC ONLINE",)))

        self.assertTrue(result.is_found)

    def test_no_match_returns_not_found_result(self) -> None:
        finder = GameWindowFinder(FakeWindowProvider([make_candidate(title="Calculator")]))

        result = finder.find(GameWindowSearchQuery(title_contains=("FC ONLINE",)))

        self.assertEqual(result.status, "not_found")
        self.assertIsNone(result.selected)
        self.assertEqual(result.candidates, ())

    def test_multiple_matches_return_ambiguous_result(self) -> None:
        finder = GameWindowFinder(
            FakeWindowProvider(
                [
                    make_candidate(hwnd=1, title="FC ONLINE"),
                    make_candidate(hwnd=2, title="FC ONLINE - Second"),
                ]
            )
        )

        result = finder.find(GameWindowSearchQuery(title_contains=("FC ONLINE",)))

        self.assertEqual(result.status, "ambiguous")
        self.assertTrue(result.is_ambiguous)
        self.assertEqual(len(result.candidates), 2)

    def test_hidden_windows_are_ignored_by_default(self) -> None:
        provider = FakeWindowProvider([make_candidate(visible=False)])
        finder = GameWindowFinder(provider)

        result = finder.find(GameWindowSearchQuery(title_contains=("FC ONLINE",)))

        self.assertEqual(result.status, "not_found")
        self.assertEqual(provider.calls[0]["include_hidden"], False)

    def test_include_hidden_can_find_hidden_windows(self) -> None:
        provider = FakeWindowProvider([make_candidate(visible=False)])
        finder = GameWindowFinder(provider)

        result = finder.find(GameWindowSearchQuery(title_contains=("FC ONLINE",), include_hidden=True))

        self.assertEqual(result.status, "found")
        self.assertEqual(provider.calls[0]["include_hidden"], True)

    def test_minimized_window_is_reported_clearly(self) -> None:
        finder = GameWindowFinder(FakeWindowProvider([make_candidate(minimized=True)]))

        result = finder.find()

        self.assertTrue(result.selected.minimized)
        self.assertTrue(result.to_dict()["selected"]["minimized"])

    def test_candidate_includes_client_area_coordinate_data(self) -> None:
        candidate = make_candidate()

        data = candidate.to_dict()

        self.assertEqual(data["hwnd"], 100)
        self.assertEqual(data["window_rect"]["width"], 1280)
        self.assertEqual(data["client_origin"], {"x": 14, "y": 51})
        self.assertEqual(data["client_size"], {"width": 1280, "height": 720})
        self.assertEqual(data["client_bounds"]["size"], {"width": 1280, "height": 720})

    def test_search_result_serialization_is_stable(self) -> None:
        finder = GameWindowFinder(FakeWindowProvider([make_candidate()]))

        data = finder.find().to_dict()

        self.assertEqual(data["status"], "found")
        self.assertEqual(data["candidate_count"], 1)
        self.assertEqual(data["query"]["title_contains"], ("FC ONLINE",))
        self.assertTrue(data["metadata"]["client_area_coordinates"])

    def test_source_safety_has_no_out_of_scope_dependencies(self) -> None:
        source_paths = [
            Path("src/fc_auto/window/game_window.py"),
            Path("src/fc_auto/window/game_window_finder.py"),
            Path("src/fc_auto/window/window_provider.py"),
        ]
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "ScreenCaptureService",
            "mss",
            "packet",
            "SetWindowPos",
            "MoveWindow",
        )
        for path in source_paths:
            source = path.read_text(encoding="utf-8")
            for token in forbidden:
                with self.subTest(path=path, token=token):
                    self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
