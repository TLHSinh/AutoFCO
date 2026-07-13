from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import ctypes
import sys
from typing import Any, Callable

from fc_auto.window.game_window import GameWindowError


BASE_DPI = 96
SUPPORTED_COORDINATE_MODES = ("logical", "physical")


@dataclass(frozen=True, slots=True)
class DpiAwarenessResult:
    requested: bool
    enabled: bool
    method: str
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.requested, bool) or not isinstance(self.enabled, bool):
            raise GameWindowError("DPI awareness flags must be booleans.")
        object.__setattr__(self, "method", _text(self.method, "method"))
        object.__setattr__(self, "message", _text(self.message, "message"))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "requested": self.requested,
            "enabled": self.enabled,
            "method": self.method,
            "message": self.message,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class DpiWindowDiagnostics:
    hwnd: int
    hwnd_dpi: int
    dpi_scale: float
    coordinate_mode: str
    raw_client_size: dict[str, int]
    estimated_physical_client_size: dict[str, int]
    raw_client_origin: dict[str, int]
    estimated_physical_client_origin: dict[str, int]
    geometry_space: str
    dpi_virtualized: bool
    profile_size_matches: bool
    physical_capture_compatible: bool
    warning: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.hwnd, int) or isinstance(self.hwnd, bool) or self.hwnd < 0:
            raise GameWindowError("DPI diagnostic hwnd must be a non-negative integer.")
        if not isinstance(self.hwnd_dpi, int) or self.hwnd_dpi <= 0:
            raise GameWindowError("Window DPI must be a positive integer.")
        if self.dpi_scale <= 0:
            raise GameWindowError("DPI scale must be positive.")
        object.__setattr__(self, "coordinate_mode", normalize_coordinate_mode(self.coordinate_mode))
        if self.geometry_space not in {"logical_pixels", "physical_pixels", "uncertain"}:
            raise GameWindowError("DPI geometry_space is invalid.")
        for name in (
            "dpi_virtualized",
            "profile_size_matches",
            "physical_capture_compatible",
        ):
            if not isinstance(getattr(self, name), bool):
                raise GameWindowError(f"{name} must be a boolean.")
        object.__setattr__(self, "raw_client_size", deepcopy(self.raw_client_size))
        object.__setattr__(self, "estimated_physical_client_size", deepcopy(self.estimated_physical_client_size))
        object.__setattr__(self, "raw_client_origin", deepcopy(self.raw_client_origin))
        object.__setattr__(self, "estimated_physical_client_origin", deepcopy(self.estimated_physical_client_origin))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def effective_client_size(self) -> dict[str, int]:
        if self.coordinate_mode == "physical" and self.geometry_space == "logical_pixels":
            return deepcopy(self.estimated_physical_client_size)
        return deepcopy(self.raw_client_size)

    @property
    def effective_client_origin(self) -> dict[str, int]:
        if self.coordinate_mode == "physical" and self.geometry_space == "logical_pixels":
            return deepcopy(self.estimated_physical_client_origin)
        return deepcopy(self.raw_client_origin)

    def to_dict(self) -> dict[str, Any]:
        return {
            "hwnd": self.hwnd,
            "hwnd_dpi": self.hwnd_dpi,
            "dpi_scale": self.dpi_scale,
            "coordinate_mode": self.coordinate_mode,
            "raw_client_size": deepcopy(self.raw_client_size),
            "estimated_physical_client_size": deepcopy(self.estimated_physical_client_size),
            "raw_client_origin": deepcopy(self.raw_client_origin),
            "estimated_physical_client_origin": deepcopy(self.estimated_physical_client_origin),
            "effective_client_size": self.effective_client_size,
            "effective_client_origin": self.effective_client_origin,
            "geometry_space": self.geometry_space,
            "dpi_virtualized": self.dpi_virtualized,
            "profile_size_matches": self.profile_size_matches,
            "physical_capture_compatible": self.physical_capture_compatible,
            "warning": self.warning,
            "metadata": deepcopy(self.metadata),
        }


class DpiAwarenessService:
    def __init__(
        self,
        *,
        platform_name: str | None = None,
        awareness_requester: Callable[[], tuple[bool, str, str]] | None = None,
        dpi_reader: Callable[[int], int | None] | None = None,
    ) -> None:
        self._platform_name = platform_name or sys.platform
        self._awareness_requester = awareness_requester
        self._dpi_reader = dpi_reader

    def request_process_awareness(self) -> DpiAwarenessResult:
        if self._platform_name != "win32":
            return DpiAwarenessResult(
                requested=False,
                enabled=False,
                method="unsupported_platform",
                message="Windows DPI awareness is unavailable on this platform.",
            )
        try:
            enabled, method, message = (
                self._awareness_requester() if self._awareness_requester is not None else _request_windows_awareness()
            )
            return DpiAwarenessResult(
                requested=True,
                enabled=bool(enabled),
                method=method,
                message=message,
            )
        except Exception as exc:
            return DpiAwarenessResult(
                requested=True,
                enabled=False,
                method="failed",
                message=f"Could not request DPI awareness: {exc}",
                metadata={"error_type": type(exc).__name__},
            )

    def inspect_window(
        self,
        *,
        hwnd: int,
        client_width: int,
        client_height: int,
        origin_x: int,
        origin_y: int,
        coordinate_mode: str,
        expected_width: int | None = None,
        expected_height: int | None = None,
        tolerance_px: int = 0,
        physical_capture_compatible: bool = False,
    ) -> DpiWindowDiagnostics:
        mode = normalize_coordinate_mode(coordinate_mode)
        dpi = self._read_window_dpi(hwnd)
        scale = dpi / BASE_DPI
        raw_size = {"width": client_width, "height": client_height}
        raw_origin = {"x": origin_x, "y": origin_y}
        raw_matches = _size_matches(raw_size, expected_width, expected_height, tolerance_px)
        scaled_physical_size = {
            "width": round(client_width * scale),
            "height": round(client_height * scale),
        }
        scaled_physical_origin = {"x": round(origin_x * scale), "y": round(origin_y * scale)}
        physical_size = scaled_physical_size
        physical_origin = scaled_physical_origin
        estimated_matches = _size_matches(physical_size, expected_width, expected_height, tolerance_px)

        if mode == "logical":
            geometry_space = "logical_pixels"
            profile_matches = raw_matches
            virtualized = scale != 1.0
            warning = None
        elif raw_matches:
            geometry_space = "physical_pixels"
            profile_matches = True
            virtualized = False
            physical_size = deepcopy(raw_size)
            physical_origin = deepcopy(raw_origin)
            warning = None
        elif estimated_matches and scale != 1.0:
            geometry_space = "logical_pixels"
            profile_matches = True
            virtualized = True
            warning = (
                f"Window geometry is logical {client_width}x{client_height} at {scale * 100:.0f}% scale, "
                f"estimated physical client size is {physical_size['width']}x{physical_size['height']}. "
                "Using physical profile after DPI-scale validation."
            )
        else:
            geometry_space = "uncertain"
            profile_matches = False
            virtualized = scale != 1.0
            warning = "Window geometry could not be validated against the selected coordinate profile."

        return DpiWindowDiagnostics(
            hwnd=hwnd,
            hwnd_dpi=dpi,
            dpi_scale=scale,
            coordinate_mode=mode,
            raw_client_size=raw_size,
            estimated_physical_client_size=physical_size,
            raw_client_origin=raw_origin,
            estimated_physical_client_origin=physical_origin,
            geometry_space=geometry_space,
            dpi_virtualized=virtualized,
            profile_size_matches=profile_matches,
            physical_capture_compatible=physical_capture_compatible,
            warning=warning,
            metadata={"base_dpi": BASE_DPI},
        )

    def _read_window_dpi(self, hwnd: int) -> int:
        if self._dpi_reader is not None:
            value = self._dpi_reader(hwnd)
            return int(value) if value else BASE_DPI
        if self._platform_name != "win32":
            return BASE_DPI
        try:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            get_dpi = getattr(user32, "GetDpiForWindow", None)
            if get_dpi is None:
                return BASE_DPI
            value = int(get_dpi(hwnd))
            return value if value > 0 else BASE_DPI
        except Exception:
            return BASE_DPI


def normalize_coordinate_mode(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise GameWindowError("coordinate_mode must be logical or physical.")
    mode = value.strip().lower()
    aliases = {"logical_pixels": "logical", "physical_pixels": "physical"}
    mode = aliases.get(mode, mode)
    if mode not in SUPPORTED_COORDINATE_MODES:
        raise GameWindowError("coordinate_mode must be logical or physical.")
    return mode


def _size_matches(size: dict[str, int], width: int | None, height: int | None, tolerance: int) -> bool:
    if width is None or height is None:
        return False
    return abs(size["width"] - width) <= tolerance and abs(size["height"] - height) <= tolerance


def _request_windows_awareness() -> tuple[bool, str, str]:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    per_monitor_v2 = ctypes.c_void_p(-4)
    setter = getattr(user32, "SetProcessDpiAwarenessContext", None)
    if setter is not None and setter(per_monitor_v2):
        return (True, "SetProcessDpiAwarenessContext", "Per-monitor V2 DPI awareness is enabled.")
    try:
        shcore = ctypes.WinDLL("shcore", use_last_error=True)
        result = int(shcore.SetProcessDpiAwareness(2))
        if result in (0, -2147024891):
            return (True, "SetProcessDpiAwareness", "Per-monitor DPI awareness is enabled or already set.")
    except Exception:
        pass
    legacy = getattr(user32, "SetProcessDPIAware", None)
    if legacy is not None and legacy():
        return (True, "SetProcessDPIAware", "System DPI awareness is enabled.")
    return (False, "unavailable", "Windows did not enable process DPI awareness.")


def _text(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise GameWindowError(f"{field_name} must be a non-empty string.")
    return value.strip()
