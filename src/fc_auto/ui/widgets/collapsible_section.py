from __future__ import annotations

from typing import Any

try:  # pragma: no cover - import availability is environment-dependent.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QToolButton, QVBoxLayout, QWidget

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    Qt = None
    QToolButton = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    QWidget = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


if PYSIDE_AVAILABLE:

    class CollapsibleSection(QWidget):  # type: ignore[misc]
        def __init__(self, title: str, content: QWidget, *, expanded: bool = False) -> None:
            super().__init__()
            self.toggle_button = QToolButton()
            self.toggle_button.setText(title)
            self.toggle_button.setCheckable(True)
            self.toggle_button.setChecked(expanded)
            self.toggle_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.toggle_button.toggled.connect(self.set_expanded)
            self.content = content
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(4)
            layout.addWidget(self.toggle_button)
            layout.addWidget(content)
            self.set_expanded(expanded)

        @property
        def is_expanded(self) -> bool:
            return self.toggle_button.isChecked()

        def set_title(self, title: str) -> None:
            self.toggle_button.setText(title)

        def set_expanded(self, expanded: bool) -> None:
            self.toggle_button.blockSignals(True)
            self.toggle_button.setChecked(expanded)
            self.toggle_button.blockSignals(False)
            self.toggle_button.setArrowType(
                Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow
            )
            self.content.setVisible(expanded)

else:

    class CollapsibleSection:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create CollapsibleSection.") from _PYSIDE_IMPORT_ERROR
