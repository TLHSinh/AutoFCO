from __future__ import annotations

from typing import Any, Iterable

from fc_auto.ui.theme import UI_METRICS

try:  # pragma: no cover - import availability is environment-dependent.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QGridLayout, QLabel, QSizePolicy, QWidget

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    Qt = None
    QGridLayout = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QSizePolicy = object  # type: ignore[assignment]
    QWidget = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


if PYSIDE_AVAILABLE:

    class KeyValuePanel(QWidget):  # type: ignore[misc]
        def __init__(self, rows: Iterable[tuple[str, QLabel]]) -> None:
            super().__init__()
            self.layout_grid = QGridLayout(self)
            self.layout_grid.setContentsMargins(0, 0, 0, 0)
            self.layout_grid.setHorizontalSpacing(UI_METRICS.space_md)
            self.layout_grid.setVerticalSpacing(UI_METRICS.space_xs)
            self.rows: list[tuple[QLabel, QLabel]] = []
            for label_text, value in rows:
                label = QLabel(label_text)
                label.setObjectName("keyValueLabel")
                label.setWordWrap(False)
                value.setObjectName("keyValueValue")
                value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                value.setMinimumWidth(0)
                value.setWordWrap(True)
                value.setAccessibleName(label_text)
                self.rows.append((label, value))

        def set_label(self, index: int, text: str) -> None:
            self.rows[index][0].setText(text)
            self.rows[index][1].setAccessibleName(text)

        def reflow(self, *, stacked: bool) -> None:
            for label, value in self.rows:
                self.layout_grid.removeWidget(label)
                self.layout_grid.removeWidget(value)
            if stacked:
                for index, (label, value) in enumerate(self.rows):
                    base = index * 2
                    self.layout_grid.addWidget(label, base, 0)
                    self.layout_grid.addWidget(value, base + 1, 0)
                self.layout_grid.setColumnStretch(0, 1)
            else:
                for row, (label, value) in enumerate(self.rows):
                    self.layout_grid.addWidget(label, row, 0)
                    self.layout_grid.addWidget(value, row, 1)
                self.layout_grid.setColumnStretch(1, 1)


else:

    class KeyValuePanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create KeyValuePanel.") from _PYSIDE_IMPORT_ERROR
