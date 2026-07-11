from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from fc_auto.window.fixed_coordinate_profile import WindowNormalizationProfile
from fc_auto.window.game_window import (
    GameWindowCandidate,
    GameWindowError,
    GameWindowSearchQuery,
)
from fc_auto.window.game_window_finder import GameWindowFinder
from fc_auto.window.window_provider import WindowProvider, WindowsWindowProvider


@dataclass(frozen=True, slots=True)
class WindowGeometrySnapshot:
    candidate: GameWindowCandidate
    non_client_width: int
    non_client_height: int
    client_offset_x: int
    client_offset_y: int

    @classmethod
    def from_candidate(cls, candidate: GameWindowCandidate) -> "WindowGeometrySnapshot":
        return cls(
            candidate=candidate,
            non_client_width=candidate.window_rect.width - candidate.client_bounds.width,
            non_client_height=candidate.window_rect.height - candidate.client_bounds.height,
            client_offset_x=candidate.client_bounds.origin_x - candidate.window_rect.left,
            client_offset_y=candidate.client_bounds.origin_y - candidate.window_rect.top,
        )

    def __post_init__(self) -> None:
        for field_name in ("non_client_width", "non_client_height", "client_offset_x", "client_offset_y"):
            value = getattr(self, field_name)
            if not isinstance(value, int) or isinstance(value, bool):
                raise GameWindowError(f"{field_name} must be an integer.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate": self.candidate.to_dict(),
            "window_rect": self.candidate.window_rect.to_dict(),
            "client_origin": self.candidate.client_origin,
            "client_size": self.candidate.client_size,
            "non_client_size": {
                "width": self.non_client_width,
                "height": self.non_client_height,
            },
            "client_offset": {
                "x": self.client_offset_x,
                "y": self.client_offset_y,
            },
        }


@dataclass(frozen=True, slots=True)
class WindowNormalizationResult:
    profile: WindowNormalizationProfile
    status: str
    ready: bool
    message: str
    before: WindowGeometrySnapshot | None = None
    after: WindowGeometrySnapshot | None = None
    requested_outer_width: int | None = None
    requested_outer_height: int | None = None
    moved_resized: bool = False
    candidates: tuple[GameWindowCandidate, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        status = self.status.strip()
        if status not in {"ready", "not_ready", "not_found", "ambiguous"}:
            raise GameWindowError("Normalization status must be ready, not_ready, not_found, or ambiguous.")
        object.__setattr__(self, "status", status)
        if not isinstance(self.ready, bool):
            raise GameWindowError("ready must be a boolean.")
        if not isinstance(self.moved_resized, bool):
            raise GameWindowError("moved_resized must be a boolean.")
        object.__setattr__(self, "candidates", tuple(self.candidates))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile": self.profile.to_dict(),
            "status": self.status,
            "ready": self.ready,
            "message": self.message,
            "before": self.before.to_dict() if self.before is not None else None,
            "after": self.after.to_dict() if self.after is not None else None,
            "requested_outer_size": {
                "width": self.requested_outer_width,
                "height": self.requested_outer_height,
            },
            "moved_resized": self.moved_resized,
            "candidate_count": len(self.candidates),
            "candidates": [candidate.to_dict() for candidate in self.candidates],
            "metadata": deepcopy(self.metadata),
        }


class WindowNormalizer:
    def __init__(self, provider: WindowProvider | None = None) -> None:
        self._provider = provider or WindowsWindowProvider()
        self._finder = GameWindowFinder(self._provider)

    def normalize(
        self,
        query: GameWindowSearchQuery | None = None,
        profile: WindowNormalizationProfile | None = None,
    ) -> WindowNormalizationResult:
        search_query = query or GameWindowSearchQuery()
        normalization_profile = profile or WindowNormalizationProfile.fc_online_1280x720_fixed()
        search_result = self._finder.find(search_query)

        if search_result.status == "not_found":
            return WindowNormalizationResult(
                profile=normalization_profile,
                status="not_found",
                ready=False,
                message="No matching FC Online window was found; normalization was not attempted.",
                candidates=search_result.candidates,
            )
        if search_result.status == "ambiguous":
            return WindowNormalizationResult(
                profile=normalization_profile,
                status="ambiguous",
                ready=False,
                message="Multiple matching FC Online windows were found; normalization was not attempted.",
                candidates=search_result.candidates,
            )

        selected = search_result.selected
        if selected is None:
            raise GameWindowError("Found search result did not include a selected window.")
        before = WindowGeometrySnapshot.from_candidate(selected)
        if not selected.visible:
            return WindowNormalizationResult(
                profile=normalization_profile,
                status="not_ready",
                ready=False,
                before=before,
                message="Selected FC Online window is not visible; normalization was not attempted.",
                candidates=(selected,),
            )
        if selected.minimized:
            return WindowNormalizationResult(
                profile=normalization_profile,
                status="not_ready",
                ready=False,
                before=before,
                message="Selected FC Online window is minimized; normalization was not attempted.",
                candidates=(selected,),
            )

        requested_outer_width = normalization_profile.desired_client_width + before.non_client_width
        requested_outer_height = normalization_profile.desired_client_height + before.non_client_height
        moved = self._provider.move_resize_window(
            selected.hwnd,
            normalization_profile.desired_window_left,
            normalization_profile.desired_window_top,
            requested_outer_width,
            requested_outer_height,
        )
        if not moved:
            return WindowNormalizationResult(
                profile=normalization_profile,
                status="not_ready",
                ready=False,
                before=before,
                requested_outer_width=requested_outer_width,
                requested_outer_height=requested_outer_height,
                message="Window move/resize request failed.",
                candidates=(selected,),
            )

        reread = self._provider.get_window(selected.hwnd)
        if reread is None:
            return WindowNormalizationResult(
                profile=normalization_profile,
                status="not_ready",
                ready=False,
                before=before,
                requested_outer_width=requested_outer_width,
                requested_outer_height=requested_outer_height,
                moved_resized=True,
                message="Window was moved/resized, but could not be re-read afterward.",
                candidates=(selected,),
            )

        after = WindowGeometrySnapshot.from_candidate(reread)
        ready, message = _verify_after_snapshot(after, normalization_profile)
        return WindowNormalizationResult(
            profile=normalization_profile,
            status="ready" if ready else "not_ready",
            ready=ready,
            before=before,
            after=after,
            requested_outer_width=requested_outer_width,
            requested_outer_height=requested_outer_height,
            moved_resized=True,
            message=message,
            candidates=(reread,),
            metadata={"client_area_coordinates": True},
        )


def _verify_after_snapshot(
    snapshot: WindowGeometrySnapshot,
    profile: WindowNormalizationProfile,
) -> tuple[bool, str]:
    candidate = snapshot.candidate
    if not candidate.visible:
        return (False, "Window was normalized but is not visible.")
    if candidate.minimized:
        return (False, "Window was normalized but appears minimized.")
    width_delta = abs(candidate.client_bounds.width - profile.desired_client_width)
    height_delta = abs(candidate.client_bounds.height - profile.desired_client_height)
    if width_delta > profile.tolerance_px or height_delta > profile.tolerance_px:
        return (
            False,
            "Client size is outside tolerance after normalization: "
            f"width_delta={width_delta}, height_delta={height_delta}, tolerance={profile.tolerance_px}.",
        )
    return (True, "Window normalization verified; client size is within tolerance.")
