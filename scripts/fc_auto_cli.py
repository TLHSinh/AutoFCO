from __future__ import annotations

import argparse
import importlib
from pathlib import Path
import sys
from typing import Callable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))


_COMMAND_MODULES: dict[str, str] = {
    "run-live-buy-workflow": "scripts.run_live_buy_workflow",
    "run-live-sell-workflow": "scripts.run_live_sell_workflow",
    "check-game-window": "scripts.check_game_window",
    "inspect-game-geometry": "scripts.inspect_game_geometry",
    "benchmark-digit-templates": "scripts.benchmark_digit_templates",
    "capture-fixed-profile-regions": "scripts.capture_fixed_profile_regions",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Internal FC Auto CLI dispatcher for packaged UI subprocesses."
    )
    parser.add_argument(
        "--fc-auto-cli",
        action="store_true",
        help="Compatibility flag accepted by the packaged GUI/CLI launchers.",
    )
    parser.add_argument("command", nargs="?", choices=sorted(_COMMAND_MODULES))
    parser.add_argument("args", nargs=argparse.REMAINDER)
    return parser


def dispatch(argv: list[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] == "--fc-auto-cli":
        raw_args = raw_args[1:]
    parser = build_parser()
    if not raw_args or raw_args[0] in {"-h", "--help"}:
        parser.print_help()
        return 0
    command = raw_args[0]
    if command not in _COMMAND_MODULES:
        print(f"Unknown internal CLI command: {command}", file=sys.stderr)
        parser.print_usage(sys.stderr)
        return 2
    module = importlib.import_module(_COMMAND_MODULES[command])
    main_func = getattr(module, "main", None)
    if not callable(main_func):
        print(f"Internal CLI command has no callable main(): {command}", file=sys.stderr)
        return 2
    return int(main_func(raw_args[1:]))


def main(argv: list[str] | None = None) -> int:
    return dispatch(argv)


if __name__ == "__main__":
    raise SystemExit(main())
