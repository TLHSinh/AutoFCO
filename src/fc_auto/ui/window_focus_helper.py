from __future__ import annotations

import ctypes
from dataclasses import dataclass
import os


@dataclass(frozen=True, slots=True)
class FocusWindowResult:
    success: bool
    hwnd: int | None = None
    title: str = ""
    message: str = ""


def focus_window_by_title(title_contains: str) -> FocusWindowResult:
    needle = title_contains.strip().casefold()
    if not needle:
        return FocusWindowResult(False, message="Window title text is required.")
    if os.name != "nt":
        return FocusWindowResult(False, message="Window focus is supported on Windows only.")

    try:
        user32 = ctypes.windll.user32
        matches: list[tuple[int, str]] = []
        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def collect(hwnd: int, _lparam: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = int(user32.GetWindowTextLengthW(hwnd))
            if length <= 0:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, len(buffer))
            title = buffer.value
            if needle in title.casefold():
                matches.append((int(hwnd), title))
            return True

        if not user32.EnumWindows(callback_type(collect), 0):
            return FocusWindowResult(False, message="Could not enumerate desktop windows.")
        if len(matches) != 1:
            reason = "not found" if not matches else "ambiguous"
            return FocusWindowResult(
                False,
                message=f"FC Online window match is {reason}; found {len(matches)} candidates.",
            )
        hwnd, title = matches[0]
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        success = bool(user32.SetForegroundWindow(hwnd))
        return FocusWindowResult(
            success,
            hwnd=hwnd,
            title=title,
            message="FC Online window focused." if success else "Windows rejected foreground focus.",
        )
    except (AttributeError, OSError, TypeError, ValueError) as exc:
        return FocusWindowResult(False, message=f"Could not focus FC Online: {exc}")
