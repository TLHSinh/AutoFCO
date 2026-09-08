from __future__ import annotations

from typing import Any

try:  # pragma: no cover - availability depends on the desktop environment.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    Qt = None
    QHBoxLayout = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QSizePolicy = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    QWidget = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


if PYSIDE_AVAILABLE:

    class AppHeader(QWidget):  # type: ignore[misc]
        """Compact application identity and read-only safety context."""

        def __init__(self, parent: QWidget | None = None) -> None:
            super().__init__(parent)
            self.setObjectName("appHeader")
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

            root = QHBoxLayout(self)
            root.setContentsMargins(12, 8, 12, 8)
            root.setSpacing(10)

            identity = QVBoxLayout()
            identity.setSpacing(0)
            self.title_label = QLabel("FC Auto Live BUY")
            self.title_label.setObjectName("appTitle")
            self.subtitle_label = QLabel("BUY-only control · CLI safety authoritative")
            self.subtitle_label.setObjectName("appSubtitle")
            self.subtitle_label.setSizePolicy(
                QSizePolicy.Policy.Ignored,
                QSizePolicy.Policy.Fixed,
            )
            identity.addWidget(self.title_label)
            identity.addWidget(self.subtitle_label)
            root.addLayout(identity, 1)

            self.context_row = QHBoxLayout()
            self.context_row.setSpacing(5)
            self.admin_chip = self._chip("Admin —")
            self.profile_chip = self._chip("Profile —")
            self.hotkey_chip = self._chip("Alt+S")
            for chip in (self.admin_chip, self.profile_chip, self.hotkey_chip):
                self.context_row.addWidget(chip)
            root.addLayout(self.context_row)

            self.setAccessibleName("FC Auto Live BUY application header")
            self.setAccessibleDescription(
                "Read-only application, profile, administrator, and emergency hotkey context."
            )

        def reflow(self, width: int) -> None:
            """Reduce noncritical header detail without changing safety state."""
            self.subtitle_label.setVisible(width >= 420)
            self.profile_chip.setVisible(width >= 520)
            self.hotkey_chip.setVisible(width >= 360)

        def _chip(self, text: str) -> QLabel:
            chip = QLabel(text)
            chip.setObjectName("headerChip")
            chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            chip.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            return chip

        def update_context(
            self,
            *,
            admin_ok: bool,
            profile: str,
            profile_validated: bool,
            hotkey: str,
        ) -> None:
            self.admin_chip.setText("Admin OK" if admin_ok else "Admin required")
            self.admin_chip.setProperty("tone", "success" if admin_ok else "danger")
            self.profile_chip.setText(profile or "Profile not inspected")
            self.profile_chip.setToolTip(profile or "Profile not inspected")
            self.profile_chip.setProperty(
                "tone",
                "success" if profile_validated else "warning",
            )
            self.hotkey_chip.setText(hotkey)
            self.hotkey_chip.setToolTip(f"Emergency Stop: {hotkey}")
            for chip in (self.admin_chip, self.profile_chip, self.hotkey_chip):
                chip.style().unpolish(chip)
                chip.style().polish(chip)

        def retranslate(self, language: str) -> None:
            if language == "vi":
                self.subtitle_label.setText("Điều khiển BUY · CLI giữ quyền an toàn")
                self.setAccessibleName("Tiêu đề ứng dụng FC Auto Live BUY")
            else:
                self.subtitle_label.setText("BUY-only control · CLI safety authoritative")
                self.setAccessibleName("FC Auto Live BUY application header")

        def reflow(self, width: int) -> None:
            compact = width < 520
            self.subtitle_label.setVisible(not compact)
            self.profile_chip.setVisible(width >= 420)


else:

    class AppHeader:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create AppHeader.") from _PYSIDE_IMPORT_ERROR
