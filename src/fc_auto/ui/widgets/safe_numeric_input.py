from __future__ import annotations

from typing import Any

try:  # pragma: no cover - import availability is environment-dependent.
    from PySide6.QtWidgets import (
        QAbstractSpinBox,
        QComboBox,
        QDoubleSpinBox,
        QSpinBox,
        QTimeEdit,
    )

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    QAbstractSpinBox = object  # type: ignore[assignment]
    QComboBox = object  # type: ignore[assignment]
    QDoubleSpinBox = object  # type: ignore[assignment]
    QSpinBox = object  # type: ignore[assignment]
    QTimeEdit = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


if PYSIDE_AVAILABLE:

    class _WheelBlockedMixin:
        """Prevent accidental value changes while preserving parent scrolling."""

        def wheelEvent(self, event: Any) -> None:  # noqa: N802 - Qt override
            # Focus can remain on an editor after the pointer moves elsewhere, so a
            # focus check is not a reliable expression of user intent. Values are
            # changed with the step buttons, keyboard, or combo popup instead.
            event.ignore()


    class SafeSpinBox(_WheelBlockedMixin, QSpinBox):  # type: ignore[misc]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)


    class SafeDoubleSpinBox(_WheelBlockedMixin, QDoubleSpinBox):  # type: ignore[misc]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)


    class SafeTimeEdit(_WheelBlockedMixin, QTimeEdit):  # type: ignore[misc]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)


    class SafeComboBox(_WheelBlockedMixin, QComboBox):  # type: ignore[misc]
        """Combo box whose selection cannot be changed by the mouse wheel."""

else:

    class SafeSpinBox:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required for numeric inputs.") from _PYSIDE_IMPORT_ERROR


    class SafeDoubleSpinBox(SafeSpinBox):  # type: ignore[no-redef]
        pass


    class SafeTimeEdit(SafeSpinBox):  # type: ignore[no-redef]
        pass


    class SafeComboBox(SafeSpinBox):  # type: ignore[no-redef]
        pass
