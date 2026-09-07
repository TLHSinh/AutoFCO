from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run safe smoke checks against a packaged FC Auto app.")
    parser.add_argument(
        "--app-dir",
        type=Path,
        default=Path("dist") / "FC Auto Live BUY",
        help="Packaged application directory.",
    )
    parser.add_argument("--timeout-seconds", type=int, default=30)
    return parser


def _exe(app_dir: Path, name: str) -> Path:
    suffix = ".exe" if sys.platform.startswith("win") else ""
    return app_dir / f"{name}{suffix}"


def _run(command: list[str], *, cwd: Path, timeout_seconds: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout_seconds,
        check=False,
    )


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    app_dir = args.app_dir.resolve()
    gui_exe = _exe(app_dir, "FC Auto Live BUY")
    cli_exe = _exe(app_dir, "FC Auto Live BUY CLI")
    try:
        _require(gui_exe.exists(), f"Missing GUI executable: {gui_exe}")
        _require(cli_exe.exists(), f"Missing CLI helper executable: {cli_exe}")
        for relative in (
            "configs/fixed_profiles/profile_registry.json",
            "configs/ocr_digit_templates",
            "configs/ui",
            "assets/icons/icon_auto_full.ico",
            "exports/logs",
            "exports/diagnostics",
            "exports/captures",
            "README_RUN.txt",
        ):
            _require((app_dir / relative).exists(), f"Missing packaged resource: {relative}")

        writable_probe = app_dir / "exports" / "logs" / ".smoke_write_probe"
        writable_probe.write_text("ok", encoding="utf-8")
        writable_probe.unlink()

        dry_run = _run(
            [str(cli_exe), "--fc-auto-cli", "run-live-buy-workflow", "--dry-run-info"],
            cwd=app_dir,
            timeout_seconds=args.timeout_seconds,
        )
        _require(dry_run.returncode == 0, dry_run.stderr or dry_run.stdout)
        _require("Controlled Live BUY Workflow" in dry_run.stdout, "Dry-run info did not route correctly.")

        inspect_help = _run(
            [str(cli_exe), "--fc-auto-cli", "inspect-game-geometry", "--help"],
            cwd=app_dir,
            timeout_seconds=args.timeout_seconds,
        )
        _require(inspect_help.returncode == 0, inspect_help.stderr or inspect_help.stdout)
        _require("Inspect FC Online geometry" in inspect_help.stdout, "Inspect help did not route correctly.")

        readme = (app_dir / "README_RUN.txt").read_text(encoding="utf-8")
        _require("C:\\Users\\ASUS" not in readme, "README_RUN.txt contains a developer absolute path.")
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"PACKAGED_SMOKE_FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"PACKAGED_SMOKE_PASSED: {app_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
