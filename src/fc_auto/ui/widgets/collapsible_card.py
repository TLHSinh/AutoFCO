from __future__ import annotations

from typing import Any

from fc_auto.ui.theme import UI_METRICS

try:  # pragma: no cover - import availability is environment-dependent.
    from PySide6.QtCore import QEvent, Qt, Signal
    from PySide6.QtGui import QFontMetrics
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
    QEvent = object  # type: ignore[assignment]
    QFontMetrics = object  # type: ignore[assignment]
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
            self._summary_text = summary
            self._summary_tone = "neutral"

            self.toggle_button = QToolButton()
            self.toggle_button.setObjectName("cardHeaderButton")
            self.toggle_button.setCheckable(True)
            self.toggle_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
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
            self.summary_label.setAccessibleName("Section summary")

            self.content = content
            self.content.setObjectName("cardContent")
            self.content.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Maximum
            )

            header = QWidget()
            header.setObjectName("cardHeader")
            header_layout = QHBoxLayout(header)
            header_layout.setContentsMargins(0, 0, 0, 0)
            header_layout.setSpacing(UI_METRICS.space_sm)
            header_layout.addWidget(self.toggle_button, 1)
            header_layout.addWidget(self.summary_label, 0)

            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
            layout.addWidget(header)
            layout.addWidget(self.content)

            self.toggle_button.toggled.connect(self.set_expanded)
            self.set_title(title)
            self.set_summary(summary)
            self.set_expanded(expanded)

        @property
        def is_expanded(self) -> bool:
            return self.toggle_button.isChecked()

        def set_title(self, title: str) -> None:
            self.toggle_button.setText(title)
            self.toggle_button.setAccessibleName(title)
            self._update_accessible_description()

        def set_summary(self, summary: str, *, tone: str = "neutral") -> None:
            self._summary_text = summary
            self._summary_tone = tone
            self.summary_label.setToolTip(summary)
            self.summary_label.setVisible(bool(summary))
            self.summary_label.setProperty("summaryTone", tone)
            self.summary_label.style().unpolish(self.summary_label)
            self.summary_label.style().polish(self.summary_label)
            self._elide_summary()
            self._update_accessible_description()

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
            self._update_accessible_description()
            if changed:
                self.toggled.emit(bool(expanded))

        def resizeEvent(self, event: QEvent) -> None:
            super().resizeEvent(event)
            self._elide_summary()

        def _elide_summary(self) -> None:
            if not self._summary_text:
                self.summary_label.clear()
                return
            available = max(42, min(190, self.width() // 2))
            metrics = QFontMetrics(self.summary_label.font())
            self.summary_label.setText(
                metrics.elidedText(
                    self._summary_text,
                    Qt.TextElideMode.ElideRight,
                    available,
                )
            )

        def _update_accessible_description(self) -> None:
            state = "expanded" if self.toggle_button.isChecked() else "collapsed"
            summary = f"; {self._summary_text}" if self._summary_text else ""
            self.toggle_button.setAccessibleDescription(f"{state}{summary}")


else:

    class CollapsibleCard:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create CollapsibleCard.") from _PYSIDE_IMPORT_ERROR
