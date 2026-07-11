from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.window.game_window import GameWindowSearchQuery
from fc_auto.window.game_window_finder import GameWindowFinder
from fc_auto.window.window_provider import WindowsWindowProvider


class GameWindowFinderIntegrationTests(unittest.TestCase):
    def test_windows_provider_can_be_constructed_without_fc_online_running(self) -> None:
        provider = WindowsWindowProvider()

        self.assertIsInstance(provider, WindowsWindowProvider)

    def test_real_provider_list_windows_is_read_only_and_serializable(self) -> None:
        provider = WindowsWindowProvider()

        windows = provider.enumerate_windows()

        self.assertIsInstance(windows, list)
        for window in windows[:3]:
            data = window.to_dict()
            self.assertIn("hwnd", data)
            self.assertIn("client_origin", data)
            self.assertIn("client_size", data)

    def test_finder_not_found_result_is_clear_when_title_is_unlikely(self) -> None:
        finder = GameWindowFinder(WindowsWindowProvider())

        result = finder.find(GameWindowSearchQuery(title_contains=("__FC_AUTO_UNLIKELY_WINDOW_TITLE__",)))

        self.assertEqual(result.status, "not_found")
        self.assertIn("No matching", result.message)

    def test_source_safety_has_no_real_automation_dependencies(self) -> None:
        source_paths = [
            Path("src/fc_auto/window/game_window.py"),
            Path("src/fc_auto/window/game_window_finder.py"),
            Path("src/fc_auto/window/window_provider.py"),
            Path("scripts/check_game_window.py"),
        ]
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "ScreenCaptureService",
            "mss",
            "SetWindowPos",
            "MoveWindow",
            "packet",
        )
        for path in source_paths:
            source = path.read_text(encoding="utf-8")
            for token in forbidden:
                with self.subTest(path=path, token=token):
                    self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
