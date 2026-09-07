from __future__ import annotations

import argparse
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_APP_NAME = "FC Auto Live BUY"
DEFAULT_SPEC_PATH = PROJECT_ROOT / "build_specs" / "fc_auto_live_buy.spec"
DEFAULT_ICON_DIR = PROJECT_ROOT / "assets" / "icons"


README_RUN_TEXT = """FC Auto Live BUY

Cach chay:
1. Giai nen toan bo thu muc.
2. Right-click FC Auto Live BUY.exe.
3. Chon Run as administrator neu chay Monitor-Test hoac Execute BUY.
4. Khong di chuyen rieng file exe ra khoi thu muc nay.
5. Logs nam trong exports/logs.
6. Diagnostics nam trong exports/diagnostics.

Luu y:
- Chay thu khong submit.
- Chay mua that co the dat mot lenh BUY that.
- Alt+S la phim dung khan cap.
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build the Windows portable FC Auto Live BUY app.")
    parser.add_argument("--clean", action="store_true", help="Clean previous PyInstaller build output.")
    parser.add_argument("--onedir", action="store_true", default=True, help="Build one-folder release.")
    parser.add_argument("--onefile", action="store_true", help="Reserved for a future one-file bundle.")
    parser.add_argument("--zip", action="store_true", help="Create a zip archive under the release directory.")
    parser.add_argument(
        "--skip-build",
        action="store_true",
        help="Reuse an existing dist app folder without running PyInstaller again.",
    )
    parser.add_argument("--name", default=DEFAULT_APP_NAME, help="Application folder/executable name.")
    parser.add_argument("--icon", type=Path, help="Optional Windows .ico file.")
    parser.add_argument("--dist-dir", type=Path, default=PROJECT_ROOT / "dist")
    parser.add_argument("--release-dir", type=Path, default=PROJECT_ROOT / "release")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    return parser


def locate_icon(icon_override: Path | None = None) -> Path:
    if icon_override is not None:
        icon_path = icon_override if icon_override.is_absolute() else PROJECT_ROOT / icon_override
        if icon_path.exists() and icon_path.suffix.lower() == ".ico":
            return icon_path
        raise FileNotFoundError(f"Icon must be an existing .ico file: {icon_path}")
    preferred = DEFAULT_ICON_DIR / "icon_auto_full.ico"
    if preferred.exists():
        return preferred
    icons = sorted(DEFAULT_ICON_DIR.glob("*.ico"))
    if icons:
        return icons[0]
    raise FileNotFoundError(
        "No .ico icon was found under assets/icons. Convert the provided PNG/JPG/WebP icon to .ico "
        "or pass --icon PATH."
    )


def verify_pyinstaller_available() -> None:
    if importlib.util.find_spec("PyInstaller") is None:
        raise RuntimeError(
            "PyInstaller is not installed. Install build dependencies, then run "
            "`python scripts/build_windows_app.py --clean --onedir` again."
        )


def copy_runtime_tree(source: Path, destination: Path) -> None:
    if not source.exists():
        return
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination)


def prepare_portable_folder(app_dir: Path) -> None:
    copy_runtime_tree(PROJECT_ROOT / "configs" / "fixed_profiles", app_dir / "configs" / "fixed_profiles")
    copy_runtime_tree(PROJECT_ROOT / "configs" / "ocr_digit_templates", app_dir / "configs" / "ocr_digit_templates")
    copy_runtime_tree(PROJECT_ROOT / "configs" / "ui", app_dir / "configs" / "ui")
    copy_runtime_tree(PROJECT_ROOT / "assets", app_dir / "assets")
    for relative in ("exports/logs", "exports/diagnostics", "exports/captures"):
        (app_dir / relative).mkdir(parents=True, exist_ok=True)
    (app_dir / "README_RUN.txt").write_text(README_RUN_TEXT, encoding="utf-8")


def create_zip(app_dir: Path, release_dir: Path, name: str) -> Path:
    release_dir.mkdir(parents=True, exist_ok=True)
    archive_path = release_dir / f"{name}.zip"
    if archive_path.exists():
        archive_path.unlink()
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for item in app_dir.rglob("*"):
            archive.write(item, item.relative_to(app_dir.parent))
    return archive_path


def run_pyinstaller(args: argparse.Namespace, icon_path: Path) -> int:
    if args.onefile:
        print("One-file packaging is reserved for a future ticket; building onedir instead.")
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        str(args.spec),
        "--distpath",
        str(args.dist_dir),
        "--workpath",
        str(PROJECT_ROOT / "build"),
    ]
    if args.clean:
        command.insert(4, "--clean")
    env = os.environ.copy()
    env["FC_AUTO_BUILD_ICON"] = str(icon_path)
    completed = subprocess.run(command, cwd=PROJECT_ROOT, env=env, check=False)
    return int(completed.returncode)


def main(argv: list[str] | None = None) -> int:
    parsed = build_parser().parse_args(argv)
    if not sys.platform.startswith("win"):
        print("This build script targets Windows portable releases.", file=sys.stderr)
        return 2
    app_dir = parsed.dist_dir / parsed.name
    if not parsed.skip_build:
        try:
            icon_path = locate_icon(parsed.icon)
            verify_pyinstaller_available()
        except (FileNotFoundError, RuntimeError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(f"Using icon: {icon_path}")
        code = run_pyinstaller(parsed, icon_path)
        if code != 0:
            return code
    else:
        print(f"Reusing existing release folder: {app_dir}")
    if not app_dir.exists():
        print(f"Expected app folder does not exist: {app_dir}", file=sys.stderr)
        return 1
    if not parsed.skip_build:
        prepare_portable_folder(app_dir)
    print(f"Release folder: {app_dir}")
    if parsed.zip:
        archive_path = create_zip(app_dir, parsed.release_dir, parsed.name)
        print(f"Zip archive: {archive_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
