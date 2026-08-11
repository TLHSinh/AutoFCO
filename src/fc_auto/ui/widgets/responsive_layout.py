from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

try:  # pragma: no cover - import availability is environment-dependent.
    from PySide6.QtWidgets import QGridLayout, QLabel, QWidget

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    QGridLayout = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QWidget = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


@dataclass(frozen=True, slots=True)
class FormItem:
    label: QLabel
    field: QWidget


if PYSIDE_AVAILABLE:

    class ResponsiveGrid(QWidget):  # type: ignore[misc]
        def __init__(self, widgets: Iterable[QWidget] = ()) -> None:
            super().__init__()
            self.layout_grid = QGridLayout(self)
            self.layout_grid.setContentsMargins(0, 0, 0, 0)
            self.layout_grid.setHorizontalSpacing(6)
            self.layout_grid.setVerticalSpacing(6)
            self.widgets = list(widgets)

        def set_widgets(self, widgets: Iterable[QWidget]) -> None:
            self.widgets = list(widgets)

        def reflow(self, columns: int) -> None:
            for widget in self.widgets:
                self.layout_grid.removeWidget(widget)
            column_count = max(1, int(columns))
            for index, widget in enumerate(self.widgets):
                row, column = divmod(index, column_count)
                self.layout_grid.addWidget(widget, row, column)
            for column in range(column_count):
                self.layout_grid.setColumnStretch(column, 1)


    class ResponsiveForm(QWidget):  # type: ignore[misc]
        def __init__(self, items: Iterable[FormItem] = ()) -> None:
            super().__init__()
            self.layout_grid = QGridLayout(self)
            self.layout_grid.setContentsMargins(0, 0, 0, 0)
            self.layout_grid.setHorizontalSpacing(8)
            self.layout_grid.setVerticalSpacing(6)
            self.items = list(items)

        def set_items(self, items: Iterable[FormItem]) -> None:
            self.items = list(items)

        def reflow(self, *, stacked: bool, pairs_per_row: int = 1) -> None:
            for item in self.items:
                self.layout_grid.removeWidget(item.label)
                self.layout_grid.removeWidget(item.field)
            if stacked:
                for row, item in enumerate(self.items):
                    base = row * 2
                    self.layout_grid.addWidget(item.label, base, 0)
                    self.layout_grid.addWidget(item.field, base + 1, 0)
                self.layout_grid.setColumnStretch(0, 1)
                return
            pair_count = max(1, int(pairs_per_row))
            for index, item in enumerate(self.items):
                row, pair = divmod(index, pair_count)
                column = pair * 2
                self.layout_grid.addWidget(item.label, row, column)
                self.layout_grid.addWidget(item.field, row, column + 1)
                self.layout_grid.setColumnStretch(column + 1, 1)


else:

    class ResponsiveGrid:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create ResponsiveGrid.") from _PYSIDE_IMPORT_ERROR

    class ResponsiveForm:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create ResponsiveForm.") from _PYSIDE_IMPORT_ERROR

