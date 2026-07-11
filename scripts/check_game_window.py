from __future__ import annotations

from argparse import ArgumentParser
import json
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fc_auto.window.game_window import GameWindowSearchQuery
from fc_auto.window.game_window_finder import GameWindowFinder


DEFAULT_TITLE = "FC ONLINE"


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description="Find and report the FC Online game window.")
    parser.add_argument("--dry-run-info", action="store_true", help="Print safety guidance and query defaults.")
    parser.add_argument("--find-window", action="store_true", help="Enumerate visible windows and find the game window.")
    parser.add_argument("--title-contains", default=DEFAULT_TITLE, help="Case-insensitive title substring to match.")
    parser.add_argument("--list-windows", action="store_true", help="List visible top-level windows with titles.")
    parser.add_argument("--include-hidden", action="store_true", help="Include hidden top-level windows in diagnostics.")
    parser.add_argument("--output-json", help="Optional path for writing diagnostic JSON.")
    args = parser.parse_args(argv)

    print("Game Window Diagnostic")
    print("Mode: find-window only; no move, resize, capture, click, typing, or workflow execution.")
    print(f"Title contains: {args.title_contains}")
    print(f"Include hidden: {'yes' if args.include_hidden else 'no'}")

    if args.dry_run_info or (not args.find_window and not args.list_windows):
        print("\nNo window enumeration was requested.")
        print("Use --find-window --title-contains \"FC ONLINE\" after manually opening the game.")
        print("Use --list-windows for a read-only diagnostic list of titled top-level windows.")
        print("Client-area coordinates are reported as the future fixed-coordinate source of truth.")
        print("This script does not move or resize windows and does not perform workflow actions.")
        return 0

    finder = GameWindowFinder()
    output: dict[str, object] = {}

    if args.list_windows:
        windows = finder.list_windows(include_hidden=args.include_hidden)
        output["windows"] = [window.to_dict() for window in windows]
        _print_windows(windows)

    if args.find_window:
        query = GameWindowSearchQuery(title_contains=(args.title_contains,), include_hidden=args.include_hidden)
        result = finder.find(query)
        output["search_result"] = result.to_dict()
        _print_search_result(result)

    if args.output_json:
        output_path = Path(args.output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
        print(f"\nWrote game-window diagnostic JSON: {_display_path(output_path)}")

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


def _display_path(path: Path) -> Path | str:
    if not path.is_absolute() or not path.exists():
        return path
    try:
        return path.relative_to(REPO_ROOT)
    except ValueError:
        return str(path)


if __name__ == "__main__":
    raise SystemExit(main())
