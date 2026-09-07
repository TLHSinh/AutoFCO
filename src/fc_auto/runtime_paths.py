from __future__ import annotations

from pathlib import Path
import sys


def is_frozen_app() -> bool:
    return bool(getattr(sys, "frozen", False))


def source_project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def app_root() -> Path:
    if is_frozen_app():
        return Path(sys.executable).resolve().parent
    return source_project_root()


def bundle_root() -> Path:
    if is_frozen_app():
        return Path(getattr(sys, "_MEIPASS", app_root())).resolve()
    return source_project_root()


def resolve_resource_path(relative_path: str | Path) -> Path:
    path = Path(relative_path)
    if path.is_absolute():
        return path
    external_path = app_root() / path
    if external_path.exists():
        return external_path
    bundled_path = bundle_root() / path
    if bundled_path.exists():
        return bundled_path
    return external_path


def ensure_portable_runtime_dirs(root: str | Path | None = None) -> None:
    base = Path(root) if root is not None else app_root()
    for relative in (
        Path("exports/logs"),
        Path("exports/diagnostics"),
        Path("exports/captures"),
        Path("configs/ui"),
    ):
        (base / relative).mkdir(parents=True, exist_ok=True)


def bundled_cli_executable(app_name: str = "FC Auto Live BUY CLI") -> Path:
    suffix = ".exe" if sys.platform.startswith("win") else ""
    return app_root() / f"{app_name}{suffix}"
