from __future__ import annotations

from typing import Any

try:  # pragma: no cover - import availability is environment-dependent.
    from PySide6.QtCore import Qt, Signal
    from PySide6.QtWidgets import (
        QHBoxLayout,
        QLabel,
        QSizePolicy,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    Qt = None
    Signal = None
    QHBoxLayout = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QSizePolicy = object  # type: ignore[assignment]
    QToolButton = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    QWidget = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


if PYSIDE_AVAILABLE:

    class CollapsibleCard(QWidget):  # type: ignore[misc]
        """Compact card whose complete header row toggles its content."""

        toggled = Signal(bool)

        def __init__(
            self,
            title: str,
            content: QWidget,
            *,
            expanded: bool = False,
            summary: str = "",
        ) -> None:
            super().__init__()
            self.setObjectName("collapsibleCard")
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Maximum)

            self.toggle_button = QToolButton()
            self.toggle_button.setObjectName("cardHeaderButton")
            self.toggle_button.setCheckable(True)
            self.toggle_button.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonTextBesideIcon
            )
            self.toggle_button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
            )
            self.toggle_button.setMinimumWidth(0)

            self.summary_label = QLabel(summary)
            self.summary_label.setObjectName("cardHeaderSummary")
            self.summary_label.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.summary_label.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
            )
            self.summary_label.setMinimumWidth(0)

            self.content = content
            self.content.setObjectName("cardContent")
            self.content.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Maximum
            )

            header = QWidget()
            header.setObjectName("cardHeader")
            header_layout = QHBoxLayout(header)
            header_layout.setContentsMargins(0, 0, 0, 0)
            header_layout.setSpacing(6)
            header_layout.addWidget(self.toggle_button, 1)
            header_layout.addWidget(self.summary_label, 0)

            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
            layout.addWidget(header)
            layout.addWidget(self.content)

            self.toggle_button.toggled.connect(self.set_expanded)
            self.set_title(title)
            self.set_expanded(expanded)

        @property
        def is_expanded(self) -> bool:
            return self.toggle_button.isChecked()

        def set_title(self, title: str) -> None:
            self.toggle_button.setText(title)
            self.toggle_button.setAccessibleName(title)

        def set_summary(self, summary: str) -> None:
            self.summary_label.setText(summary)
            self.summary_label.setToolTip(summary)
            self.summary_label.setVisible(bool(summary))

        def set_expanded(self, expanded: bool) -> None:
            changed = self.toggle_button.isChecked() != bool(expanded)
            self.toggle_button.blockSignals(True)
            self.toggle_button.setChecked(bool(expanded))
            self.toggle_button.blockSignals(False)
            self.toggle_button.setArrowType(
                Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow
            )
            self.content.setVisible(bool(expanded))
            self.toggle_button.setAccessibleDescription(
                "expanded" if expanded else "collapsed"
            )
            if changed:
                self.toggled.emit(bool(expanded))


else:

    class CollapsibleCard:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create CollapsibleCard.") from _PYSIDE_IMPORT_ERROR

