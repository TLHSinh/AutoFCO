from __future__ import annotations

from argparse import ArgumentParser
import json
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fc_auto.window.fixed_coordinate_profile import WindowNormalizationProfile
from fc_auto.window.game_window import GameWindowSearchQuery
from fc_auto.window.game_window_finder import GameWindowFinder
from fc_auto.window.window_normalizer import WindowNormalizer
from fc_auto.window.dpi_awareness import DpiAwarenessService


DEFAULT_TITLE = "FC ONLINE"


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description="Find and report the FC Online game window.")
    parser.add_argument("--dry-run-info", action="store_true", help="Print safety guidance and query defaults.")
    parser.add_argument("--find-window", action="store_true", help="Enumerate visible windows and find the game window.")
    parser.add_argument("--title-contains", default=DEFAULT_TITLE, help="Case-insensitive title substring to match.")
    parser.add_argument("--list-windows", action="store_true", help="List visible top-level windows with titles.")
    parser.add_argument("--include-hidden", action="store_true", help="Include hidden top-level windows in diagnostics.")
    parser.add_argument("--normalize-window", action="store_true", help="Explicitly move/resize the matched game window.")
    parser.add_argument("--desired-client-width", type=int, default=1280, help="Desired game client width.")
    parser.add_argument("--desired-client-height", type=int, default=720, help="Desired game client height.")
    parser.add_argument("--desired-window-left", type=int, default=0, help="Desired outer window left position.")
    parser.add_argument("--desired-window-top", type=int, default=0, help="Desired outer window top position.")
    parser.add_argument("--tolerance-px", type=int, default=5, help="Allowed client-size verification tolerance.")
    parser.add_argument("--output-json", help="Optional path for writing diagnostic JSON.")
    parser.add_argument("--dpi-info", action="store_true", help="Request DPI awareness and print DPI geometry diagnostics.")
    args = parser.parse_args(argv)

    print("Game Window Diagnostic")
    if args.normalize_window:
        print("Mode: fixed-window normalization; no capture, click, typing, or workflow execution.")
    else:
        print("Mode: find-window only; no move, resize, capture, click, typing, or workflow execution.")
    print(f"Title contains: {args.title_contains}")
    print(f"Include hidden: {'yes' if args.include_hidden else 'no'}")

    if args.dry_run_info or (not args.find_window and not args.list_windows and not args.normalize_window):
        print("\nNo window enumeration was requested.")
        print("Use --find-window --title-contains \"FC ONLINE\" after manually opening the game.")
        print("Use --list-windows for a read-only diagnostic list of titled top-level windows.")
        print("Use --normalize-window only when you explicitly want to move/resize the game window.")
        print("Client-area coordinates are reported as the future fixed-coordinate source of truth.")
        print("This script does not capture, click, type, or perform workflow actions.")
        return 0

    output: dict[str, object] = {}
    query = GameWindowSearchQuery(title_contains=(args.title_contains,), include_hidden=args.include_hidden)
    dpi_service = DpiAwarenessService() if args.dpi_info else None
    if dpi_service is not None:
        awareness = dpi_service.request_process_awareness()
        output["dpi_awareness"] = awareness.to_dict()
        print(f"\nDPI awareness: {'enabled' if awareness.enabled else 'not enabled'} via {awareness.method}")
        print(awareness.message)

    if args.normalize_window:
        profile = WindowNormalizationProfile(
            desired_client_width=args.desired_client_width,
            desired_client_height=args.desired_client_height,
            desired_window_left=args.desired_window_left,
            desired_window_top=args.desired_window_top,
            tolerance_px=args.tolerance_px,
        )
        print("\nRequested profile:")
        print(f"  profile_id: {profile.profile_id}")
        print(f"  coordinate_space: {profile.coordinate_space}")
        print(f"  desired_client_size: {profile.desired_client_width}x{profile.desired_client_height}")
        print(f"  desired_window_position: left={profile.desired_window_left} top={profile.desired_window_top}")
        print(f"  tolerance_px: {profile.tolerance_px}")
        result = WindowNormalizer().normalize(query, profile)
        output["normalization_result"] = result.to_dict()
        _print_normalization_result(result)
        if dpi_service is not None and result.after is not None:
            diagnostics = _inspect_dpi(dpi_service, result.after.candidate, args.tolerance_px)
            output["dpi_info"] = diagnostics.to_dict()
            _print_dpi_info(diagnostics)

        if args.output_json:
            _write_output_json(args.output_json, output)
        return 0

    finder = GameWindowFinder()

    if args.list_windows:
        windows = finder.list_windows(include_hidden=args.include_hidden)
        output["windows"] = [window.to_dict() for window in windows]
        _print_windows(windows)
        if dpi_service is not None:
            output["windows_dpi"] = [_inspect_dpi(dpi_service, window, args.tolerance_px).to_dict() for window in windows]

    if args.find_window:
        result = finder.find(query)
        output["search_result"] = result.to_dict()
        _print_search_result(result)
        if dpi_service is not None and result.selected is not None:
            diagnostics = _inspect_dpi(dpi_service, result.selected, args.tolerance_px)
            output["dpi_info"] = diagnostics.to_dict()
            _print_dpi_info(diagnostics)

    if args.output_json:
        _write_output_json(args.output_json, output)

    return 0


def _print_windows(windows) -> None:  # type: ignore[no-untyped-def]
    print(f"\nWindows: {len(windows)}")
    for window in windows:
        minimized = " minimized" if window.minimized else ""
        print(f"  hwnd={window.hwnd} title={window.title!r} class={window.class_name!r}{minimized}")


def _print_search_result(result) -> None:  # type: ignore[no-untyped-def]
    print(f"\nCandidates: {len(result.candidates)}")
    if result.selected is not None:
        print("Selected:")
        _print_candidate(result.selected)
    elif result.candidates:
        print("Ambiguous candidates:")
        for candidate in result.candidates:
            _print_candidate(candidate, prefix="  ")
    print(f"Status: {result.status.upper()}")
    print(result.message)


def _print_candidate(candidate, *, prefix: str = "") -> None:  # type: ignore[no-untyped-def]
    rect = candidate.window_rect
    client = candidate.client_bounds
    print(f"{prefix}hwnd: {candidate.hwnd}")
    print(f"{prefix}title: {candidate.title}")
    print(f"{prefix}class_name: {candidate.class_name}")
    print(f"{prefix}process_id: {candidate.process_id}")
    print(f"{prefix}process_name: {candidate.process_name}")
    print(
        f"{prefix}window_rect: left={rect.left}, top={rect.top}, right={rect.right}, bottom={rect.bottom}, "
        f"width={rect.width}, height={rect.height}"
    )
    print(f"{prefix}client_origin: x={client.origin_x}, y={client.origin_y}")
    print(f"{prefix}client_size: width={client.width}, height={client.height}")
    print(f"{prefix}visible: {str(candidate.visible).lower()}")
    print(f"{prefix}minimized: {str(candidate.minimized).lower() if candidate.minimized is not None else 'unknown'}")


def _print_normalization_result(result) -> None:  # type: ignore[no-untyped-def]
    if result.before is not None:
        print("\nBefore:")
        _print_snapshot(result.before)
    if result.requested_outer_width is not None and result.requested_outer_height is not None:
        print("\nRequested outer size:")
        print(f"  width={result.requested_outer_width}, height={result.requested_outer_height}")
    if result.after is not None:
        print("\nAfter:")
        _print_snapshot(result.after)
    if result.candidates and result.after is None and result.before is None:
        print(f"\nCandidates: {len(result.candidates)}")
        for candidate in result.candidates:
            _print_candidate(candidate, prefix="  ")
    print(f"\nStatus: {result.status.upper()}")
    print(f"Ready: {str(result.ready).lower()}")
    print(result.message)


def _inspect_dpi(service, candidate, tolerance_px: int):  # type: ignore[no-untyped-def]
    return service.inspect_window(
        hwnd=candidate.hwnd,
        client_width=candidate.client_bounds.width,
        client_height=candidate.client_bounds.height,
        origin_x=candidate.client_bounds.origin_x,
        origin_y=candidate.client_bounds.origin_y,
        coordinate_mode="physical",
        expected_width=1920,
        expected_height=1080,
        tolerance_px=tolerance_px,
        physical_capture_compatible=False,
    )


def _print_dpi_info(diagnostics) -> None:  # type: ignore[no-untyped-def]
    print("\nDPI Diagnostics:")
    print(f"  hwnd_dpi: {diagnostics.hwnd_dpi}")
    print(f"  dpi_scale: {diagnostics.dpi_scale}")
    print(f"  coordinate_mode: {diagnostics.coordinate_mode}")
    print(f"  raw_client_size: {diagnostics.raw_client_size}")
    print(f"  estimated_physical_client_size: {diagnostics.estimated_physical_client_size}")
    print(f"  geometry_space: {diagnostics.geometry_space}")
    print(f"  dpi_virtualized: {str(diagnostics.dpi_virtualized).lower()}")
    print(f"  profile_size_matches: {str(diagnostics.profile_size_matches).lower()}")
    if diagnostics.warning:
        print(f"  warning: {diagnostics.warning}")


def _print_snapshot(snapshot) -> None:  # type: ignore[no-untyped-def]
    candidate = snapshot.candidate
    rect = candidate.window_rect
    client = candidate.client_bounds
    print(f"  hwnd: {candidate.hwnd}")
    print(f"  title: {candidate.title}")
    print(f"  window_rect: left={rect.left}, top={rect.top}, width={rect.width}, height={rect.height}")
    print(f"  client_origin: x={client.origin_x}, y={client.origin_y}")
    print(f"  client_size: {client.width}x{client.height}")
    print(f"  non_client_size: width={snapshot.non_client_width}, height={snapshot.non_client_height}")
    print(f"  client_offset: x={snapshot.client_offset_x}, y={snapshot.client_offset_y}")
    print(f"  visible: {str(candidate.visible).lower()}")
    print(f"  minimized: {str(candidate.minimized).lower() if candidate.minimized is not None else 'unknown'}")


def _write_output_json(output_json: str, output: dict[str, object]) -> None:
    output_path = Path(output_json)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"\nWrote game-window diagnostic JSON: {_display_path(output_path)}")


def _display_path(path: Path) -> Path | str:
    if not path.is_absolute() or not path.exists():
        return path
    try:
        return path.relative_to(REPO_ROOT)
    except ValueError:
        return str(path)


if __name__ == "__main__":
    raise SystemExit(main())
