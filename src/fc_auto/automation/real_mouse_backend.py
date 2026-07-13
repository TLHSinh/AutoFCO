from __future__ import annotations

import ctypes
import sys
from typing import Any, Callable

from fc_auto.domain.errors import MouseControllerError


_BUTTON_FLAGS = {
    "left": (0x0002, 0x0004),
    "right": (0x0008, 0x0010),
    "middle": (0x0020, 0x0040),
}


class WindowsMouseBackend:
    """Small user32 mouse backend used only behind MouseController and ActionExecutor."""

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

    def move_to(self, x: int, y: int) -> None:
        user32 = self._require_user32()
        if not user32.SetCursorPos(int(x), int(y)):
            raise MouseControllerError(
                f"Windows SetCursorPos failed with error {ctypes.get_last_error()}."
            )

    def click(self, x: int, y: int, button: str) -> None:
        self.move_to(x, y)
        try:
            down_flag, up_flag = _BUTTON_FLAGS[button]
        except KeyError as exc:
            raise MouseControllerError(f"Unsupported Windows mouse button: {button}.") from exc
        user32 = self._require_user32()
        user32.mouse_event(down_flag, 0, 0, 0, 0)
        user32.mouse_event(up_flag, 0, 0, 0, 0)

    def _require_user32(self) -> Any:
        if self._platform_name != "win32":
            raise MouseControllerError("Real mouse actions are supported only on Windows.")
        try:
            return self._user32_factory()
        except Exception as exc:
            raise MouseControllerError(f"Could not initialize Windows mouse backend: {exc}") from exc
