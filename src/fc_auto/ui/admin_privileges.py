from __future__ import annotations

import ctypes
import os
from pathlib import Path
import subprocess
import sys


_SAFE_RELAUNCH_OPTIONS = {"--language"}


def is_running_as_admin() -> bool:
    try:
        if os.name == "nt":
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        geteuid = getattr(os, "geteuid", None)
        return bool(geteuid is not None and geteuid() == 0)
    except (AttributeError, OSError):
        return False


def build_safe_relaunch_args(argv: list[str] | None = None) -> list[str]:
    source = list(sys.argv[1:] if argv is None else argv)
    safe: list[str] = []
    index = 0
    while index < len(source):
        option = source[index]
        if option in _SAFE_RELAUNCH_OPTIONS and index + 1 < len(source):
            value = source[index + 1]
            if value in {"vi", "en"}:
                safe.extend((option, value))
            index += 2
            continue
        index += 1
    return safe


def relaunch_as_admin(script_path: Path, args: list[str], cwd: Path) -> bool:
    if os.name != "nt":
        return False
    safe_args = build_safe_relaunch_args(args)
    frozen = bool(getattr(sys, "frozen", False))
    parameters = subprocess.list2cmdline(
        safe_args if frozen else [str(script_path.resolve()), *safe_args]
    )
    try:
        result = ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            sys.executable,
            parameters,
            str(cwd.resolve()),
            1,
        )
    except (AttributeError, OSError):
        return False
    return int(result) > 32
