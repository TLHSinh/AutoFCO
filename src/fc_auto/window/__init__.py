from __future__ import annotations

from fc_auto.window.game_window import (
    GameClientBounds,
    GameWindowCandidate,
    GameWindowRect,
    GameWindowSearchQuery,
    GameWindowSearchResult,
)
from fc_auto.window.fixed_coordinate_profile import FixedCoordinateTransformer, WindowNormalizationProfile
from fc_auto.window.game_window_finder import GameWindowFinder
from fc_auto.window.window_normalizer import WindowGeometrySnapshot, WindowNormalizationResult, WindowNormalizer
from fc_auto.window.window_provider import WindowProvider, WindowsWindowProvider

__all__ = [
    "FixedCoordinateTransformer",
    "GameClientBounds",
    "GameWindowCandidate",
    "GameWindowFinder",
    "GameWindowRect",
    "GameWindowSearchQuery",
    "GameWindowSearchResult",
    "WindowGeometrySnapshot",
    "WindowNormalizationProfile",
    "WindowNormalizationResult",
    "WindowNormalizer",
    "WindowProvider",
    "WindowsWindowProvider",
]
