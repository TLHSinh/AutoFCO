from __future__ import annotations

import argparse
import ctypes
import json
from pathlib import Path
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fc_auto.window.dpi_awareness import DpiAwarenessService
from fc_auto.window.fixed_profile_registry import (
    FixedProfileRegistry,
    FixedProfileRegistryError,
    inspect_profile_geometry,
)
from fc_auto.window.window_provider import WindowsWindowProvider


DEFAULT_REGISTRY = Path("configs/fixed_profiles/profile_registry.json")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inspect FC Online geometry and fixed-profile registry matches.")
    parser.add_argument("--title-contains", default="FC ONLINE")
    parser.add_argument("--profile-registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--coordinate-mode", choices=("physical",), default="physical")
    parser.add_argument("--profile-size-tolerance-px", type=int)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    print("GEOMETRY_INSPECT_STARTED")
    print("Mode: no clicks, no OCR, no submit, no workflow execution.")
    try:
        dpi_result = DpiAwarenessService().request_process_awareness()
        registry = FixedProfileRegistry.load(args.profile_registry)
        provider = WindowsWindowProvider()
        inspection = inspect_profile_geometry(
            title_contains=args.title_contains,
            registry=registry,
            coordinate_mode=args.coordinate_mode,
            window_provider=provider,
            profile_size_tolerance_px=args.profile_size_tolerance_px,
        )
    except FixedProfileRegistryError as exc:
        print(f"GEOMETRY_PROFILE_NO_MATCH - registry error: {exc}")
        return 2

    foreground = _foreground_window_info()
    print(f"Foreground HWND: {foreground.get('hwnd')}")
    print(f"Foreground title: {foreground.get('title') or 'unknown'}")
    print(f"Monitor resolution: {_monitor_resolution()}")
    print(f"DPI awareness: {json.dumps(dpi_result.to_dict(), sort_keys=True)}")

    if inspection.candidate is None:
        print(f"GEOMETRY_PROFILE_NO_MATCH - {inspection.message}")
        print(json.dumps(inspection.to_dict(), indent=2, sort_keys=True))
        return 1

    candidate = inspection.candidate
    print(f"GEOMETRY_INSPECT_WINDOW_FOUND - hwnd={candidate.hwnd} title={candidate.title!r}")
    print(f"Window rect: {candidate.window_rect.to_dict()}")
    print(
        "GEOMETRY_INSPECT_CLIENT_SIZE - "
        f"raw={inspection.raw_client_width}x{inspection.raw_client_height} "
        f"physical={inspection.physical_client_width}x{inspection.physical_client_height} "
        f"dpi_scale={inspection.dpi_scale} source={inspection.physical_size_source}"
    )
    if inspection.status == "matched" and inspection.selected_profile is not None:
        if inspection.profile_match_mode == "tolerance":
            print(
                "PROFILE_AUTO_MATCH_TOLERANCE - "
                f"measured={inspection.measured_physical_client_width}x{inspection.measured_physical_client_height} "
                f"canonical={inspection.canonical_physical_client_width}x{inspection.canonical_physical_client_height} "
                f"delta_width={inspection.measured_delta_width} "
                f"delta_height={inspection.measured_delta_height} "
                f"tolerance_px={inspection.profile_match_tolerance_px} "
                f"selected_profile_id={inspection.selected_profile.profile_id} "
                f"selected_profile_status={inspection.selected_profile.status}"
            )
            print(
                "Profile match: Tolerance; "
                f"Measured size: {inspection.measured_physical_client_width}x{inspection.measured_physical_client_height}; "
                f"Canonical profile: {inspection.canonical_physical_client_width}x{inspection.canonical_physical_client_height}; "
                f"Delta: {inspection.measured_delta_width:+d} x {inspection.measured_delta_height:+d} px; "
                f"Allowed tolerance: {inspection.profile_match_tolerance_px} px"
            )
            print(
                "Profile match: Dung sai; "
                f"Kich thuoc do duoc: {inspection.measured_physical_client_width}x{inspection.measured_physical_client_height}; "
                f"Profile chuan: {inspection.canonical_physical_client_width}x{inspection.canonical_physical_client_height}; "
                f"Lech: {inspection.measured_delta_width:+d} x {inspection.measured_delta_height:+d} px; "
                f"Dung sai cho phep: {inspection.profile_match_tolerance_px} px"
            )
            print(inspection.profile_match_warning)
            print(
                "Da chon profile chuan bang dung sai kich thuoc. Toa do van dung profile chuan, "
                "khong scale runtime."
            )
        else:
            print(
                "PROFILE_AUTO_MATCH_EXACT - "
                f"measured={inspection.measured_physical_client_width}x{inspection.measured_physical_client_height} "
                f"canonical={inspection.canonical_physical_client_width}x{inspection.canonical_physical_client_height} "
                f"tolerance_px={inspection.profile_match_tolerance_px} "
                f"selected_profile_id={inspection.selected_profile.profile_id} "
                f"selected_profile_status={inspection.selected_profile.status}"
            )
        print(
            "GEOMETRY_PROFILE_MATCH_FOUND - "
            f"profile_id={inspection.selected_profile.profile_id} "
            f"status={inspection.selected_profile.status} "
            f"fixed_profile={inspection.selected_profile.fixed_profile}"
        )
        print(json.dumps(inspection.to_dict(), indent=2, sort_keys=True))
        return 0
    if inspection.status == "ambiguous":
        print("PROFILE_AUTO_MATCH_AMBIGUOUS - multiple physical-size profile matches found.")
        print("GEOMETRY_PROFILE_AMBIGUOUS - multiple physical-size profile matches found.")
    else:
        if inspection.canonical_physical_client_width is not None and inspection.canonical_physical_client_height is not None:
            print(
                "PROFILE_AUTO_MATCH_DELTA_TOO_LARGE - "
                f"measured={inspection.measured_physical_client_width}x{inspection.measured_physical_client_height} "
                f"nearest_canonical={inspection.canonical_physical_client_width}x{inspection.canonical_physical_client_height} "
                f"delta_width={inspection.measured_delta_width} "
                f"delta_height={inspection.measured_delta_height} "
                f"tolerance_px={inspection.profile_match_tolerance_px}"
            )
        print(
            "PROFILE_AUTO_NO_MATCH - "
            f"no registered profile match within {inspection.profile_match_tolerance_px}px tolerance."
        )
        print("GEOMETRY_PROFILE_NO_MATCH - no physical-size profile match found within tolerance.")
    print(json.dumps(inspection.to_dict(), indent=2, sort_keys=True))
    return 1


def _foreground_window_info() -> dict[str, Any]:
    if sys.platform != "win32":
        return {"hwnd": None, "title": None}
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    hwnd = int(user32.GetForegroundWindow())
    return {"hwnd": hwnd, "title": _window_title(user32, hwnd)}


def _window_title(user32: ctypes.WinDLL, hwnd: int) -> str | None:
    if not hwnd:
        return None
    length = int(user32.GetWindowTextLengthW(hwnd))
    if length <= 0:
        return None
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value.strip() or None


def _monitor_resolution() -> dict[str, int | None]:
    if sys.platform != "win32":
        return {"width": None, "height": None}
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    return {"width": int(user32.GetSystemMetrics(0)), "height": int(user32.GetSystemMetrics(1))}


if __name__ == "__main__":
    raise SystemExit(main())
