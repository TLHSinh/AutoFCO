from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from fc_auto.ui.theme import UI_METRICS

try:  # pragma: no cover - import availability is environment-dependent.
    from PySide6.QtWidgets import QGridLayout, QLabel, QSizePolicy, QWidget

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    QGridLayout = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QSizePolicy = object  # type: ignore[assignment]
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
            self.layout_grid.setHorizontalSpacing(UI_METRICS.space_sm)
            self.layout_grid.setVerticalSpacing(UI_METRICS.space_sm)
            self.widgets = list(widgets)
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Maximum)
            for widget in self.widgets:
                widget.setMinimumWidth(0)
                widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        def set_widgets(self, widgets: Iterable[QWidget]) -> None:
            self.widgets = list(widgets)
            for widget in self.widgets:
                widget.setMinimumWidth(0)
                widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        def reflow(self, columns: int) -> None:
            for widget in self.widgets:
                self.layout_grid.removeWidget(widget)
            column_count = max(1, int(columns))
            for index, widget in enumerate(self.widgets):
                row, column = divmod(index, column_count)
                self.layout_grid.addWidget(widget, row, column)
            for column in range(6):
                self.layout_grid.setColumnMinimumWidth(column, 0)
                self.layout_grid.setColumnStretch(column, 1 if column < column_count else 0)


    class ResponsiveForm(QWidget):  # type: ignore[misc]
        def __init__(self, items: Iterable[FormItem] = ()) -> None:
            super().__init__()
            self.layout_grid = QGridLayout(self)
            self.layout_grid.setContentsMargins(0, 0, 0, 0)
            self.layout_grid.setHorizontalSpacing(UI_METRICS.space_sm)
            self.layout_grid.setVerticalSpacing(UI_METRICS.space_sm)
            self.items = list(items)
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Maximum)
            self._prepare_items()

        def set_items(self, items: Iterable[FormItem]) -> None:
            self.items = list(items)
            self._prepare_items()

        def _prepare_items(self) -> None:
            for item in self.items:
                item.label.setBuddy(item.field)
                item.label.setWordWrap(True)
                item.label.setSizePolicy(
                    QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed
                )
                item.field.setMinimumWidth(0)
                if not item.field.accessibleName():
                    item.field.setAccessibleName(item.label.text())

        def reflow(self, *, stacked: bool, pairs_per_row: int = 1) -> None:
            for item in self.items:
                self.layout_grid.removeWidget(item.label)
                self.layout_grid.removeWidget(item.field)
            for column in range(6):
                self.layout_grid.setColumnMinimumWidth(column, 0)
                self.layout_grid.setColumnStretch(column, 0)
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
                self.layout_grid.setColumnStretch(column, 0)
                self.layout_grid.setColumnStretch(column + 1, 1)


else:

    class ResponsiveGrid:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create ResponsiveGrid.") from _PYSIDE_IMPORT_ERROR

    class ResponsiveForm:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create ResponsiveForm.") from _PYSIDE_IMPORT_ERROR
