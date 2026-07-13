from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import ctypes
from pathlib import Path
import sys
from typing import Any, Callable, Protocol

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.capture.screen_capture_service import ScreenCaptureService
from fc_auto.safety.focus_guard import FocusProvider
from fc_auto.safety.region_guard import SafeRegion
from fc_auto.vision.template_matcher import SearchRegion, TemplateMatcher
from fc_auto.window.dpi_awareness import DpiAwarenessService, DpiWindowDiagnostics
from fc_auto.window.fixed_coordinate_profile import FixedCoordinateProfile, FixedClickTarget
from fc_auto.window.game_window import GameWindowCandidate, GameWindowSearchQuery
from fc_auto.window.game_window_finder import GameWindowFinder
from fc_auto.window.window_provider import WindowProvider, WindowsWindowProvider
from fc_auto.workflow.live_buy_models import LiveBuyWorkflowError


REQUIRED_BUY_OCR_TARGETS = (
    "buy.max_price",
    "buy.price_input",
    "buy.order_table_last_row",
)
REQUIRED_BUY_CLICK_TARGETS = (
    "favorite.buy_open_button",
    "buy.max_price_click",
    "buy.confirm_button",
    "buy.cancel_button",
)


class BuyUiReadinessProvider(Protocol):
    def favorite_page_ready(self, snapshot: "VerifiedWindowSnapshot") -> bool:
        ...

    def confirm_button_ready(self, snapshot: "VerifiedWindowSnapshot") -> bool:
        ...


@dataclass(frozen=True, slots=True)
class VerifiedWindowSnapshot:
    candidate: GameWindowCandidate
    dpi: DpiWindowDiagnostics
    foreground: bool
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def effective_client_origin(self) -> dict[str, int]:
        return self.dpi.effective_client_origin

    @property
    def effective_client_size(self) -> dict[str, int]:
        return self.dpi.effective_client_size

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate": self.candidate.to_dict(),
            "dpi": self.dpi.to_dict(),
            "foreground": self.foreground,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class ResolvedSemanticClick:
    target_id: str
    local_point: dict[str, int]
    local_region: dict[str, int]
    screen_point: dict[str, int]
    screen_region: dict[str, int]
    window: VerifiedWindowSnapshot
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "local_point", deepcopy(self.local_point))
        object.__setattr__(self, "local_region", deepcopy(self.local_region))
        object.__setattr__(self, "screen_point", deepcopy(self.screen_point))
        object.__setattr__(self, "screen_region", deepcopy(self.screen_region))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def as_safe_region(self) -> SafeRegion:
        return SafeRegion(
            region_id=self.target_id,
            x=self.screen_region["x"],
            y=self.screen_region["y"],
            width=self.screen_region["width"],
            height=self.screen_region["height"],
            metadata={"coordinate_space": "screen_physical_pixels"},
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "local_point": deepcopy(self.local_point),
            "local_region": deepcopy(self.local_region),
            "screen_point": deepcopy(self.screen_point),
            "screen_region": deepcopy(self.screen_region),
            "window": self.window.to_dict(),
            "metadata": deepcopy(self.metadata),
        }


class GameWindowFocusProvider(FocusProvider):
    def __init__(
        self,
        expected_hwnd: int,
        *,
        foreground_hwnd_reader: Callable[[], int] | None = None,
        platform_name: str | None = None,
    ) -> None:
        self.expected_hwnd = expected_hwnd
        self._platform_name = platform_name or sys.platform
        self._foreground_hwnd_reader = foreground_hwnd_reader or self._read_foreground_hwnd

    def is_focused(self, expected_target: str | None = None) -> bool:
        del expected_target
        return self.current_hwnd() == self.expected_hwnd

    def current_hwnd(self) -> int:
        return int(self._foreground_hwnd_reader())

    def _read_foreground_hwnd(self) -> int:
        if self._platform_name != "win32":
            return 0
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        return int(user32.GetForegroundWindow())


class BuyStateVerifier:
    def __init__(
        self,
        *,
        profile: FixedCoordinateProfile,
        window_provider: WindowProvider | None = None,
        title_contains: str = "FC ONLINE",
        tolerance_px: int = 5,
        dpi_awareness_service: DpiAwarenessService | None = None,
        physical_capture_compatible: bool = True,
        foreground_hwnd_reader: Callable[[], int] | None = None,
        platform_name: str | None = None,
        readiness_provider: BuyUiReadinessProvider | None = None,
    ) -> None:
        self.profile = profile
        self.window_provider = window_provider or WindowsWindowProvider()
        self.title_contains = title_contains
        self.tolerance_px = tolerance_px
        self.dpi_awareness_service = dpi_awareness_service or DpiAwarenessService()
        self.physical_capture_compatible = physical_capture_compatible
        self.foreground_hwnd_reader = foreground_hwnd_reader
        self.platform_name = platform_name
        self.readiness_provider = readiness_provider
        self.armed_hwnd: int | None = None
        self.armed_candidate: GameWindowCandidate | None = None

    def arm(self, *, favorite_row_target: str) -> VerifiedWindowSnapshot:
        self._validate_required_profile_targets(favorite_row_target)
        snapshot = self._find_and_verify(expected_hwnd=None, require_foreground=True)
        self.armed_hwnd = snapshot.candidate.hwnd
        self.armed_candidate = snapshot.candidate
        return snapshot

    def arm_for_foreground_handoff(self, *, favorite_row_target: str) -> VerifiedWindowSnapshot:
        self._validate_required_profile_targets(favorite_row_target)
        snapshot = self._find_and_verify(expected_hwnd=None, require_foreground=False)
        self.armed_hwnd = snapshot.candidate.hwnd
        self.armed_candidate = snapshot.candidate
        return snapshot

    def verify_window(self) -> VerifiedWindowSnapshot:
        if self.armed_hwnd is None:
            raise LiveBuyWorkflowError("The live BUY verifier is not armed to a window.")
        return self._find_and_verify(expected_hwnd=self.armed_hwnd, require_foreground=True)

    def verify_armed_window_for_handoff(self) -> VerifiedWindowSnapshot:
        if self.armed_hwnd is None:
            raise LiveBuyWorkflowError("The live BUY verifier is not armed to a window.")
        return self._find_and_verify(expected_hwnd=self.armed_hwnd, require_foreground=False)

    def current_foreground_hwnd(self) -> int:
        if self.foreground_hwnd_reader is not None:
            return int(self.foreground_hwnd_reader())
        return GameWindowFocusProvider(0, platform_name=self.platform_name).current_hwnd()

    def focus_provider(self) -> GameWindowFocusProvider:
        if self.armed_hwnd is None:
            raise LiveBuyWorkflowError("The live BUY verifier is not armed to a window.")
        return GameWindowFocusProvider(
            self.armed_hwnd,
            foreground_hwnd_reader=self.foreground_hwnd_reader,
            platform_name=self.platform_name,
        )

    def resolve_click(self, target_id: str) -> ResolvedSemanticClick:
        snapshot = self.verify_window()
        try:
            target = self.profile.click_targets[target_id]
        except KeyError as exc:
            raise LiveBuyWorkflowError(f"Unknown profile click target: {target_id}.") from exc
        finding = next(
            (
                item
                for item in self.profile.validate_profile().findings
                if item.category == "click_target" and item.target_id == target_id
            ),
            None,
        )
        if finding is None or not finding.valid or finding.status != "ready":
            raise LiveBuyWorkflowError(f"Profile click target {target_id!r} is not READY.")

        local_region = self._local_guard_region(target)
        local_point = {"x": target.center_x, "y": target.center_y}
        if not _contains(local_region, local_point):
            raise LiveBuyWorkflowError(
                f"Profile click point for {target_id!r} is outside its semantic guard region."
            )
        origin = snapshot.effective_client_origin
        size = snapshot.effective_client_size
        screen_point = {"x": origin["x"] + target.center_x, "y": origin["y"] + target.center_y}
        screen_region = {
            "x": origin["x"] + local_region["x"],
            "y": origin["y"] + local_region["y"],
            "width": local_region["width"],
            "height": local_region["height"],
        }
        client_screen_region = {
            "x": origin["x"],
            "y": origin["y"],
            "width": size["width"],
            "height": size["height"],
        }
        if not _contains(client_screen_region, screen_point):
            raise LiveBuyWorkflowError(f"Resolved screen point for {target_id!r} is outside the client.")
        if not _region_inside(screen_region, client_screen_region):
            raise LiveBuyWorkflowError(f"Resolved guard region for {target_id!r} is outside the client.")
        return ResolvedSemanticClick(
            target_id=target_id,
            local_point=local_point,
            local_region=local_region,
            screen_point=screen_point,
            screen_region=screen_region,
            window=snapshot,
            metadata={"coordinate_mode": "physical", "profile_id": self.profile.profile_id},
        )

    def favorite_page_ready(self) -> bool:
        if self.readiness_provider is None:
            return False
        return bool(self.readiness_provider.favorite_page_ready(self.verify_window()))

    def confirm_button_ready(self) -> bool:
        if self.readiness_provider is None:
            return False
        return bool(self.readiness_provider.confirm_button_ready(self.verify_window()))

    def _find_and_verify(self, *, expected_hwnd: int | None, require_foreground: bool) -> VerifiedWindowSnapshot:
        result = GameWindowFinder(self.window_provider).find(
            GameWindowSearchQuery(title_contains=(self.title_contains,))
        )
        if result.selected is None:
            raise LiveBuyWorkflowError(f"FC Online window verification failed: {result.message}")
        candidate = result.selected
        if expected_hwnd is not None and candidate.hwnd != expected_hwnd:
            raise LiveBuyWorkflowError("FC Online HWND changed after arming; action blocked.")
        if expected_hwnd is not None:
            self._validate_armed_identity(candidate)
        if not candidate.visible:
            raise LiveBuyWorkflowError("FC Online window is not visible; action blocked.")
        if candidate.minimized:
            raise LiveBuyWorkflowError("FC Online window is minimized; action blocked.")
        foreground_hwnd = self.current_foreground_hwnd()
        focus = foreground_hwnd == candidate.hwnd
        if require_foreground and not focus:
            raise LiveBuyWorkflowError("FC Online is not the foreground window; action blocked.")
        dpi = self._inspect_candidate_dpi(candidate)
        return VerifiedWindowSnapshot(
            candidate=candidate,
            dpi=dpi,
            foreground=focus,
            metadata={"foreground_hwnd": foreground_hwnd, "require_foreground": require_foreground},
        )

    def _inspect_candidate_dpi(self, candidate: GameWindowCandidate) -> DpiWindowDiagnostics:
        dpi = self.dpi_awareness_service.inspect_window(
            hwnd=candidate.hwnd,
            client_width=candidate.client_bounds.width,
            client_height=candidate.client_bounds.height,
            origin_x=candidate.client_bounds.origin_x,
            origin_y=candidate.client_bounds.origin_y,
            coordinate_mode="physical",
            expected_width=self.profile.reference_client_width,
            expected_height=self.profile.reference_client_height,
            tolerance_px=self.tolerance_px,
            physical_capture_compatible=self.physical_capture_compatible,
        )
        if not dpi.profile_size_matches:
            raise LiveBuyWorkflowError("FC Online physical client geometry does not match the profile.")
        if dpi.geometry_space == "logical_pixels" and not dpi.physical_capture_compatible:
            raise LiveBuyWorkflowError("DPI-virtualized geometry lacks physical capture confirmation.")
        size = dpi.effective_client_size
        self.profile.validate_live_client_size(
            size["width"],
            size["height"],
            tolerance_px=self.tolerance_px,
        )
        return dpi

    def _validate_armed_identity(self, candidate: GameWindowCandidate) -> None:
        if self.armed_candidate is None:
            return
        armed = self.armed_candidate
        if candidate.title != armed.title:
            raise LiveBuyWorkflowError("Armed FC Online window title changed; action blocked.")
        if armed.class_name is not None and candidate.class_name != armed.class_name:
            raise LiveBuyWorkflowError("Armed FC Online window class changed; action blocked.")
        if armed.process_id is not None and candidate.process_id != armed.process_id:
            raise LiveBuyWorkflowError("Armed FC Online process id changed; action blocked.")
        if armed.process_name is not None and candidate.process_name != armed.process_name:
            raise LiveBuyWorkflowError("Armed FC Online process name changed; action blocked.")

    def _validate_required_profile_targets(self, favorite_row_target: str) -> None:
        report = self.profile.validate_profile()
        finding_by_key = {(item.category, item.target_id): item for item in report.findings}
        for target_id in (*REQUIRED_BUY_OCR_TARGETS,):
            finding = finding_by_key.get(("ocr_region", target_id))
            if finding is None or not finding.valid or finding.status != "ready":
                raise LiveBuyWorkflowError(f"Required OCR target {target_id!r} is not READY.")
        for target_id in (favorite_row_target, *REQUIRED_BUY_CLICK_TARGETS):
            finding = finding_by_key.get(("click_target", target_id))
            if finding is None or not finding.valid or finding.status != "ready":
                raise LiveBuyWorkflowError(f"Required click target {target_id!r} is not READY.")

    def _local_guard_region(self, target: FixedClickTarget) -> dict[str, int]:
        if target.bbox is not None:
            return target.bbox
        region_target = _matching_region_target(target.target_id, self.profile)
        if region_target is None:
            raise LiveBuyWorkflowError(
                f"Click target {target.target_id!r} has no bounding box or matching semantic region."
            )
        region = self.profile.get_region(region_target)
        return {"x": region.x, "y": region.y, "width": region.width, "height": region.height}


class FixedRegionTemplateReadiness:
    """Region-constrained template evidence for favorite/BUY state checks."""

    def __init__(
        self,
        *,
        profile: FixedCoordinateProfile,
        capture_service: ScreenCaptureService | None = None,
        matcher: TemplateMatcher | None = None,
        template_dir: Path | str = Path("assets/templates/fc_online"),
        threshold: float = 0.85,
        margin_px: int = 20,
    ) -> None:
        self.profile = profile
        self.capture_service = capture_service or ScreenCaptureService()
        self.matcher = matcher or TemplateMatcher(template_base_dir=template_dir)
        self.template_dir = Path(template_dir)
        self.threshold = threshold
        self.margin_px = margin_px

    def favorite_page_ready(self, snapshot: VerifiedWindowSnapshot) -> bool:
        return self._match(snapshot, "favorite.buy_open_button", "buy_button.png")

    def confirm_button_ready(self, snapshot: VerifiedWindowSnapshot) -> bool:
        return self._match(snapshot, "buy.confirm_button", "buy_confirm_button.png")

    def _match(self, snapshot: VerifiedWindowSnapshot, target_id: str, template_name: str) -> bool:
        try:
            frame = self.capture_service.capture_full_screen()
            image = _frame_to_pillow(frame)
            screen_bounds = self._screen_bounds(snapshot, target_id)
            monitor = frame.metadata.get("monitor", {})
            frame_left = int(monitor.get("left", 0))
            frame_top = int(monitor.get("top", 0))
            region = _expand_and_clamp(
                {
                    "x": screen_bounds["x"] - frame_left,
                    "y": screen_bounds["y"] - frame_top,
                    "width": screen_bounds["width"],
                    "height": screen_bounds["height"],
                },
                margin=self.margin_px,
                width=frame.width,
                height=frame.height,
            )
            result = self.matcher.match(
                image,
                self.template_dir / template_name,
                threshold=self.threshold,
                search_region=SearchRegion(region_id=target_id, **region),
                metadata={"state_evidence_only": True, "full_screen_search": False},
            )
            return result.matched
        except Exception:
            return False

    def _screen_bounds(self, snapshot: VerifiedWindowSnapshot, target_id: str) -> dict[str, int]:
        origin = snapshot.effective_client_origin
        if target_id in self.profile.regions:
            region = self.profile.get_region(target_id)
            local = {"x": region.x, "y": region.y, "width": region.width, "height": region.height}
        else:
            target = self.profile.click_targets[target_id]
            if target.bbox is None:
                raise LiveBuyWorkflowError(f"Template target {target_id!r} has no search bounds.")
            local = target.bbox
        return {
            "x": origin["x"] + local["x"],
            "y": origin["y"] + local["y"],
            "width": local["width"],
            "height": local["height"],
        }


def _matching_region_target(target_id: str, profile: FixedCoordinateProfile) -> str | None:
    if target_id in profile.regions:
        return target_id
    candidates = []
    if target_id.endswith("_click"):
        candidates.append(target_id[: -len("_click")])
    if target_id.endswith("_focus"):
        candidates.append(target_id[: -len("_focus")])
    return next((candidate for candidate in candidates if candidate in profile.regions), None)


def _contains(region: dict[str, int], point: dict[str, int]) -> bool:
    return (
        region["x"] <= point["x"] < region["x"] + region["width"]
        and region["y"] <= point["y"] < region["y"] + region["height"]
    )


def _region_inside(inner: dict[str, int], outer: dict[str, int]) -> bool:
    return (
        inner["x"] >= outer["x"]
        and inner["y"] >= outer["y"]
        and inner["x"] + inner["width"] <= outer["x"] + outer["width"]
        and inner["y"] + inner["height"] <= outer["y"] + outer["height"]
    )


def _expand_and_clamp(
    region: dict[str, int], *, margin: int, width: int, height: int
) -> dict[str, int]:
    left = max(0, region["x"] - margin)
    top = max(0, region["y"] - margin)
    right = min(width, region["x"] + region["width"] + margin)
    bottom = min(height, region["y"] + region["height"] + margin)
    return {"x": left, "y": top, "width": right - left, "height": bottom - top}


def _frame_to_pillow(frame: ImageFrame):
    from PIL import Image

    pixel_format = frame.pixel_format.upper()
    if pixel_format == "BGRA":
        return Image.frombytes("RGBA", (frame.width, frame.height), frame.data, "raw", "BGRA")
    if pixel_format in {"RGBA", "RGB", "L"}:
        return Image.frombytes(pixel_format, (frame.width, frame.height), frame.data)
    if pixel_format == "BGR":
        return Image.frombytes("RGB", (frame.width, frame.height), frame.data, "raw", "BGR")
    raise LiveBuyWorkflowError(f"Unsupported template evidence pixel format: {frame.pixel_format}.")
