from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fc_auto.window.game_window import GameWindowCandidate, GameWindowError


@dataclass(frozen=True, slots=True)
class WindowNormalizationProfile:
    profile_id: str = "fc_online_1280x720_fixed"
    coordinate_space: str = "game_client"
    desired_client_width: int = 1280
    desired_client_height: int = 720
    desired_window_left: int = 0
    desired_window_top: int = 0
    tolerance_px: int = 5

    def __post_init__(self) -> None:
        if not isinstance(self.profile_id, str) or not self.profile_id.strip():
            raise GameWindowError("Profile id must be a non-empty string.")
        if self.coordinate_space != "game_client":
            raise GameWindowError("Window normalization coordinate_space must be game_client.")
        _require_positive_int(self.desired_client_width, "desired_client_width")
        _require_positive_int(self.desired_client_height, "desired_client_height")
        _require_int(self.desired_window_left, "desired_window_left")
        _require_int(self.desired_window_top, "desired_window_top")
        if not isinstance(self.tolerance_px, int) or isinstance(self.tolerance_px, bool) or self.tolerance_px < 0:
            raise GameWindowError("tolerance_px must be a non-negative integer.")
        object.__setattr__(self, "profile_id", self.profile_id.strip())

    @classmethod
    def fc_online_1280x720_fixed(cls) -> "WindowNormalizationProfile":
        return cls()

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "coordinate_space": self.coordinate_space,
            "desired_client_size": {
                "width": self.desired_client_width,
                "height": self.desired_client_height,
            },
            "desired_window_position": {
                "left": self.desired_window_left,
                "top": self.desired_window_top,
            },
            "tolerance_px": self.tolerance_px,
        }


@dataclass(frozen=True, slots=True)
class FixedCoordinateTransformer:
    client_origin_x: int
    client_origin_y: int

    def __post_init__(self) -> None:
        _require_int(self.client_origin_x, "client_origin_x")
        _require_int(self.client_origin_y, "client_origin_y")

    @classmethod
    def from_candidate(cls, candidate: GameWindowCandidate) -> "FixedCoordinateTransformer":
        return cls(
            client_origin_x=candidate.client_bounds.origin_x,
            client_origin_y=candidate.client_bounds.origin_y,
        )

    def point_to_screen(self, x: int, y: int) -> dict[str, int]:
        _require_int(x, "x")
        _require_int(y, "y")
        return {"x": self.client_origin_x + x, "y": self.client_origin_y + y}

    def region_to_screen(self, x: int, y: int, width: int, height: int) -> dict[str, int]:
        _require_int(x, "x")
        _require_int(y, "y")
        _require_positive_int(width, "width")
        _require_positive_int(height, "height")
        return {
            "x": self.client_origin_x + x,
            "y": self.client_origin_y + y,
            "width": width,
            "height": height,
        }

    def to_dict(self) -> dict[str, dict[str, int] | str]:
        return {
            "coordinate_space": "game_client",
            "client_origin": {"x": self.client_origin_x, "y": self.client_origin_y},
        }


def _require_int(value: object, field_name: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise GameWindowError(f"{field_name} must be an integer.")


def _require_positive_int(value: object, field_name: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise GameWindowError(f"{field_name} must be a positive integer.")
