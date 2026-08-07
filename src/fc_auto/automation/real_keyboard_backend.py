from __future__ import annotations

import ctypes
import sys
from typing import Any, Callable

from fc_auto.domain.errors import KeyboardControllerError


_KEYEVENTF_KEYUP = 0x0002
_VK_CODES = {
    "esc": 0x1B,
    "escape": 0x1B,
}


class WindowsKeyboardBackend:
    """Small user32 keyboard backend used only behind KeyboardController and ActionExecutor."""

    def __init__(
        self,
        *,
        platform_name: str | None = None,
        user32_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._platform_name = platform_name or sys.platform
        self._user32_factory = user32_factory or (
            lambda: ctypes.WinDLL("user32", use_last_error=True)
        )

    def press(self, key: str) -> None:
        normalized = key.strip().lower()
        try:
            vk_code = _VK_CODES[normalized]
        except KeyError as exc:
            raise KeyboardControllerError(f"Unsupported Windows keyboard key: {key}.") from exc
        user32 = self._require_user32()
        user32.keybd_event(vk_code, 0, 0, 0)
        user32.keybd_event(vk_code, 0, _KEYEVENTF_KEYUP, 0)

    def hotkey(self, keys: tuple[str, ...]) -> None:
        raise KeyboardControllerError("WindowsKeyboardBackend hotkeys are not enabled for live BUY.")

    def type_text(self, text: str) -> None:
        raise KeyboardControllerError("WindowsKeyboardBackend text entry is not enabled for live BUY.")

    def _require_user32(self) -> Any:
        if self._platform_name != "win32":
            raise KeyboardControllerError("Real keyboard actions are supported only on Windows.")
        try:
            return self._user32_factory()
        except Exception as exc:
            raise KeyboardControllerError(f"Could not initialize Windows keyboard backend: {exc}") from exc
