from __future__ import annotations

from collections.abc import Iterable

from fc_auto.window.game_window import GameWindowCandidate, GameWindowSearchQuery, GameWindowSearchResult
from fc_auto.window.window_provider import WindowProvider, WindowsWindowProvider


class GameWindowFinder:
    def __init__(self, provider: WindowProvider | None = None) -> None:
        self._provider = provider or WindowsWindowProvider()

    def find(self, query: GameWindowSearchQuery | None = None) -> GameWindowSearchResult:
        search_query = query or GameWindowSearchQuery()
        windows = tuple(self._provider.enumerate_windows(include_hidden=search_query.include_hidden))
        candidates = tuple(candidate for candidate in windows if search_query.matches(candidate))
        if len(candidates) == 1:
            return GameWindowSearchResult(
                query=search_query,
                candidates=candidates,
                selected=candidates[0],
                status="found",
                message="Exactly one matching FC Online window was found.",
                metadata={"client_area_coordinates": True},
            )
        if len(candidates) > 1:
            return GameWindowSearchResult(
                query=search_query,
                candidates=candidates,
                status="ambiguous",
                message="Multiple matching FC Online windows were found; select one manually before continuing.",
                metadata={"client_area_coordinates": True},
            )
        return GameWindowSearchResult(
            query=search_query,
            candidates=(),
            status="not_found",
            message="No matching FC Online window was found.",
            metadata={"client_area_coordinates": True},
        )

    def list_windows(self, *, include_hidden: bool = False) -> tuple[GameWindowCandidate, ...]:
        return tuple(self._provider.enumerate_windows(include_hidden=include_hidden))


class FakeWindowProvider:
    def __init__(self, windows: Iterable[GameWindowCandidate]) -> None:
        self.windows = tuple(windows)
        self.calls: list[dict[str, bool]] = []
        self.move_resize_calls: list[dict[str, int]] = []

    def enumerate_windows(self, *, include_hidden: bool = False) -> tuple[GameWindowCandidate, ...]:
        self.calls.append({"include_hidden": include_hidden})
        if include_hidden:
            return self.windows
        return tuple(window for window in self.windows if window.visible)

    def get_window(self, hwnd: int) -> GameWindowCandidate | None:
        for window in self.windows:
            if window.hwnd == hwnd:
                return window
        return None

    def move_resize_window(self, hwnd: int, left: int, top: int, width: int, height: int) -> bool:
        self.move_resize_calls.append(
            {"hwnd": hwnd, "left": left, "top": top, "width": width, "height": height}
        )
        return False
