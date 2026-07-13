from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol
import ctypes
import sys

from fc_auto.window.game_window import GameClientBounds, GameWindowCandidate, GameWindowRect


class WindowProvider(Protocol):
    def enumerate_windows(self, *, include_hidden: bool = False) -> Iterable[GameWindowCandidate]:
        ...

    def get_window(self, hwnd: int) -> GameWindowCandidate | None:
        ...

    def move_resize_window(self, hwnd: int, left: int, top: int, width: int, height: int) -> bool:
        ...


class WindowsWindowProvider:
    """Read-only top-level window enumerator using ordinary Windows user32 APIs."""

    def enumerate_windows(self, *, include_hidden: bool = False) -> list[GameWindowCandidate]:
        if sys.platform != "win32":
            return []
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        candidates: list[GameWindowCandidate] = []

        enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def callback(hwnd: int, _lparam: int) -> bool:
            visible = bool(user32.IsWindowVisible(hwnd))
            if not include_hidden and not visible:
                return True
            title = _get_window_text(user32, hwnd)
            if not title:
                return True
            candidate = _candidate_from_hwnd(user32, hwnd, title=title, visible=visible)
            if candidate is not None:
                candidates.append(candidate)
            return True

        if not user32.EnumWindows(enum_proc(callback), 0):
            return candidates
        return candidates

    def get_window(self, hwnd: int) -> GameWindowCandidate | None:
        if sys.platform != "win32":
            return None
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        title = _get_window_text(user32, hwnd)
        if not title:
            return None
        return _candidate_from_hwnd(
            user32,
            hwnd,
            title=title,
            visible=bool(user32.IsWindowVisible(hwnd)),
        )

    def move_resize_window(self, hwnd: int, left: int, top: int, width: int, height: int) -> bool:
        if sys.platform != "win32":
            return False
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        swp_no_zorder = 0x0004
        swp_no_activate = 0x0010
        return bool(user32.SetWindowPos(hwnd, 0, left, top, width, height, swp_no_zorder | swp_no_activate))


def _candidate_from_hwnd(user32: ctypes.WinDLL, hwnd: int, *, title: str, visible: bool) -> GameWindowCandidate | None:
    window_rect = _get_window_rect(user32, hwnd)
    client_rect = _get_client_rect(user32, hwnd)
    if window_rect is None or client_rect is None:
        return None
    origin_x, origin_y = _client_origin(user32, hwnd)
    process_id = _get_process_id(user32, hwnd)
    hwnd_dpi = _get_window_dpi(user32, hwnd)
    return GameWindowCandidate(
        hwnd=int(hwnd),
        title=title,
        class_name=_get_class_name(user32, hwnd),
        process_id=process_id,
        process_name=_get_process_name(process_id),
        window_rect=window_rect,
        client_bounds=GameClientBounds(rect=client_rect, origin_x=origin_x, origin_y=origin_y),
        visible=visible,
        minimized=bool(user32.IsIconic(hwnd)),
        metadata={
            "hwnd_dpi": hwnd_dpi,
            "dpi_scale": hwnd_dpi / 96.0,
            "geometry_source": "win32_user32",
        },
    )


def _get_window_text(user32: ctypes.WinDLL, hwnd: int) -> str:
    length = int(user32.GetWindowTextLengthW(hwnd))
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value.strip()


def _get_class_name(user32: ctypes.WinDLL, hwnd: int) -> str | None:
    buffer = ctypes.create_unicode_buffer(256)
    length = int(user32.GetClassNameW(hwnd, buffer, 256))
    if length <= 0:
        return None
    return buffer.value.strip() or None


def _get_window_rect(user32: ctypes.WinDLL, hwnd: int) -> GameWindowRect | None:
    rect = _Rect()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return GameWindowRect(left=rect.left, top=rect.top, right=rect.right, bottom=rect.bottom)


def _get_client_rect(user32: ctypes.WinDLL, hwnd: int) -> GameWindowRect | None:
    rect = _Rect()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return None
    return GameWindowRect(left=rect.left, top=rect.top, right=rect.right, bottom=rect.bottom)


def _client_origin(user32: ctypes.WinDLL, hwnd: int) -> tuple[int, int]:
    point = _Point(0, 0)
    if not user32.ClientToScreen(hwnd, ctypes.byref(point)):
        return (0, 0)
    return (int(point.x), int(point.y))


def _get_process_id(user32: ctypes.WinDLL, hwnd: int) -> int | None:
    process_id = ctypes.c_ulong(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
    return int(process_id.value) if process_id.value else None


def _get_window_dpi(user32: ctypes.WinDLL, hwnd: int) -> int:
    getter = getattr(user32, "GetDpiForWindow", None)
    if getter is None:
        return 96
    value = int(getter(hwnd))
    return value if value > 0 else 96


def _get_process_name(process_id: int | None) -> str | None:
    if process_id is None or sys.platform != "win32":
        return None
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        process = kernel32.OpenProcess(0x1000, False, process_id)
        if not process:
            return None
        try:
            buffer = ctypes.create_unicode_buffer(1024)
            size = ctypes.c_ulong(len(buffer))
            if not kernel32.QueryFullProcessImageNameW(process, 0, buffer, ctypes.byref(size)):
                return None
            return buffer.value.rsplit("\\", 1)[-1] or None
        finally:
            kernel32.CloseHandle(process)
    except Exception:
        return None


class _Rect(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _Point(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_long),
        ("y", ctypes.c_long),
    ]
