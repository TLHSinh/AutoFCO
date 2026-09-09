from __future__ import annotations

import ctypes
import ctypes.wintypes
from dataclasses import dataclass
import sys
from time import monotonic
from typing import Any, Protocol

try:  # pragma: no cover - exercised in PySide6 environments.
    from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Qt, Signal
    from PySide6.QtGui import QKeySequence, QShortcut
    from PySide6.QtWidgets import (
        QAbstractSpinBox,
        QApplication,
        QLineEdit,
        QPlainTextEdit,
        QTextEdit,
        QWidget,
    )

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    QAbstractNativeEventFilter = object  # type: ignore[assignment]
    QCoreApplication = object  # type: ignore[assignment]
    QObject = object  # type: ignore[assignment]
    Qt = object  # type: ignore[assignment]
    QKeySequence = object  # type: ignore[assignment]
    QShortcut = object  # type: ignore[assignment]
    QWidget = object  # type: ignore[assignment]
    QAbstractSpinBox = object  # type: ignore[assignment]
    QApplication = object  # type: ignore[assignment]
    QLineEdit = object  # type: ignore[assignment]
    QPlainTextEdit = object  # type: ignore[assignment]
    QTextEdit = object  # type: ignore[assignment]
    Signal = None  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312


@dataclass(frozen=True, slots=True)
class ParsedHotkey:
    text: str
    modifiers: int
    virtual_key: int


class GlobalHotkeyRegistrar(Protocol):
    def register(self, hotkey: ParsedHotkey, callback: Any) -> bool:
        ...

    def unregister(self) -> None:
        ...


def parse_hotkey(text: str) -> ParsedHotkey:
    raw_parts = [part.strip() for part in text.split("+") if part.strip()]
    if len(raw_parts) < 2:
        raise ValueError("Hotkey must include at least one modifier and one key, for example Alt+S.")
    key = raw_parts[-1].upper()
    modifiers = MOD_NOREPEAT
    for modifier in raw_parts[:-1]:
        normalized = modifier.lower()
        if normalized in {"alt", "option"}:
            modifiers |= MOD_ALT
        elif normalized in {"ctrl", "control"}:
            modifiers |= MOD_CONTROL
        elif normalized == "shift":
            modifiers |= MOD_SHIFT
        else:
            raise ValueError(f"Unsupported hotkey modifier: {modifier}.")
    if len(key) != 1 or not ("A" <= key <= "Z"):
        raise ValueError("Emergency hotkey key must be A-Z.")
    canonical_modifiers = []
    if modifiers & MOD_CONTROL:
        canonical_modifiers.append("Ctrl")
    if modifiers & MOD_ALT:
        canonical_modifiers.append("Alt")
    if modifiers & MOD_SHIFT:
        canonical_modifiers.append("Shift")
    canonical_modifiers.append(key)
    return ParsedHotkey("+".join(canonical_modifiers), modifiers, ord(key))


if PYSIDE_AVAILABLE:

    class WindowsGlobalHotkeyRegistrar(QAbstractNativeEventFilter):  # type: ignore[misc]
        def __init__(self, *, hotkey_id: int = 0x4643) -> None:
            super().__init__()
            self.hotkey_id = hotkey_id
            self._registered = False
            self._callback: Any | None = None

        def register(self, hotkey: ParsedHotkey, callback: Any) -> bool:
            self.unregister()
            if sys.platform != "win32":
                return False
            user32 = ctypes.windll.user32
            ok = bool(user32.RegisterHotKey(None, self.hotkey_id, hotkey.modifiers, hotkey.virtual_key))
            if not ok:
                return False
            self._registered = True
            self._callback = callback
            QCoreApplication.instance().installNativeEventFilter(self)
            return True

        def unregister(self) -> None:
            if self._registered and sys.platform == "win32":
                ctypes.windll.user32.UnregisterHotKey(None, self.hotkey_id)
            app = QCoreApplication.instance()
            if app is not None:
                app.removeNativeEventFilter(self)
            self._registered = False
            self._callback = None

        def nativeEventFilter(self, event_type: bytes | bytearray, message: Any) -> bool:
            if sys.platform != "win32" or not self._registered:
                return False
            if b"windows" not in bytes(event_type).lower():
                return False
            try:
                msg = ctypes.cast(int(message), ctypes.POINTER(ctypes.wintypes.MSG)).contents
            except (TypeError, ValueError, OSError):
                return False
            if msg.message == WM_HOTKEY and msg.wParam == self.hotkey_id and self._callback is not None:
                self._callback()
                return True
            return False

    class EmergencyHotkeyManager(QObject):  # type: ignore[misc]
        registered = Signal(str)
        registration_failed = Signal(str, str)
        triggered = Signal(str)
        suppressed = Signal(str, str)

        def __init__(
            self,
            parent: QWidget,
            *,
            hotkey: str = "Alt+S",
            enable_global: bool = True,
            registrar: GlobalHotkeyRegistrar | None = None,
        ) -> None:
            super().__init__(parent)
            self.parent_widget = parent
            self.hotkey = hotkey
            self.enable_global = enable_global
            self.registrar = registrar or WindowsGlobalHotkeyRegistrar()
            self.shortcut = QShortcut(QKeySequence(hotkey), parent)
            self.shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            self.shortcut.setAutoRepeat(False)
            self.shortcut.activated.connect(self._emit_triggered)
            self._last_trigger_at = 0.0

        def configure(self, *, hotkey: str, enable_global: bool) -> None:
            parsed = parse_hotkey(hotkey)
            self.hotkey = parsed.text
            self.enable_global = enable_global
            self.shortcut.setKey(QKeySequence(parsed.text))
            self.register_global()

        def register_global(self) -> bool:
            self.registrar.unregister()
            if not self.enable_global:
                return False
            try:
                parsed = parse_hotkey(self.hotkey)
            except ValueError as exc:
                self.registration_failed.emit(self.hotkey, str(exc))
                return False
            try:
                ok = self.registrar.register(parsed, self._emit_triggered)
            except Exception as exc:  # pragma: no cover - defensive OS boundary.
                self.registration_failed.emit(parsed.text, str(exc))
                return False
            if ok:
                self.registered.emit(parsed.text)
                return True
            self.registration_failed.emit(parsed.text, "Global hotkey registration failed; using app shortcut only.")
            return False

        def unregister(self) -> None:
            self.registrar.unregister()

        def trigger_for_test(self) -> None:
            self._emit_triggered()

        def _emit_triggered(self) -> None:
            if self._text_entry_has_focus():
                self.suppressed.emit(self.hotkey, "TEXT_INPUT_FOCUSED")
                return
            now = monotonic()
            if now - self._last_trigger_at < 0.25:
                self.suppressed.emit(self.hotkey, "DUPLICATE_OR_AUTO_REPEAT")
                return
            self._last_trigger_at = now
            self.triggered.emit(self.hotkey)

        def _text_entry_has_focus(self) -> bool:
            app = QApplication.instance()
            if app is None or QApplication.applicationState() != Qt.ApplicationState.ApplicationActive:
                return False
            focused = QApplication.focusWidget()
            if focused is None:
                return False
            if isinstance(focused, QLineEdit) and isinstance(focused.parentWidget(), QAbstractSpinBox):
                return False
            return isinstance(focused, (QLineEdit, QTextEdit, QPlainTextEdit))

else:

    class WindowsGlobalHotkeyRegistrar:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required for UI hotkeys.") from _PYSIDE_IMPORT_ERROR

    class EmergencyHotkeyManager:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required for UI hotkeys.") from _PYSIDE_IMPORT_ERROR
