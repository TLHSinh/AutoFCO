from __future__ import annotations

import argparse
from pathlib import Path
import os
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from fc_auto.runtime_paths import app_root, ensure_portable_runtime_dirs
from fc_auto.ui.app import main as run_app


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Launch the PySide6 FC Online BUY control UI. The UI delegates live behavior to "
            "the guarded CLI through QProcess."
        )
    )
    parser.add_argument("--language", choices=("vi", "en"), help="UI language override.")
    return parser


def main(argv: list[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] == "--fc-auto-cli":
        from scripts.fc_auto_cli import dispatch

        return dispatch(raw_args)
    parser = build_parser()
    args = parser.parse_args(raw_args)
    root = app_root()
    ensure_portable_runtime_dirs(root)
    os.chdir(root)
    return run_app([str(Path(__file__).resolve())], language=args.language)


if __name__ == "__main__":
    raise SystemExit(main())
