from __future__ import annotations

from typing import Any

try:  # pragma: no cover - import availability is environment-dependent.
    from PySide6.QtWidgets import QAbstractSpinBox, QDoubleSpinBox, QSpinBox, QTimeEdit

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    QAbstractSpinBox = object  # type: ignore[assignment]
    QDoubleSpinBox = object  # type: ignore[assignment]
    QSpinBox = object  # type: ignore[assignment]
    QTimeEdit = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


if PYSIDE_AVAILABLE:

    class _WheelRequiresFocusMixin:
        """Let page scrolling pass through unless the editor has explicit focus."""

        def wheelEvent(self, event: Any) -> None:  # noqa: N802 - Qt override
            if self.hasFocus():
                super().wheelEvent(event)
                return
            event.ignore()


    class SafeSpinBox(_WheelRequiresFocusMixin, QSpinBox):  # type: ignore[misc]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)


    class SafeDoubleSpinBox(_WheelRequiresFocusMixin, QDoubleSpinBox):  # type: ignore[misc]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)


    class SafeTimeEdit(_WheelRequiresFocusMixin, QTimeEdit):  # type: ignore[misc]
        pass

else:

    class SafeSpinBox:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required for numeric inputs.") from _PYSIDE_IMPORT_ERROR


    class SafeDoubleSpinBox(SafeSpinBox):  # type: ignore[no-redef]
        pass


    class SafeTimeEdit(SafeSpinBox):  # type: ignore[no-redef]
        pass
