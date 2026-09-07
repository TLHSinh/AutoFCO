from __future__ import annotations

from collections.abc import Sequence
import sys

from fc_auto.runtime_paths import resolve_resource_path
from fc_auto.ui.main_window import MainWindow, PYSIDE_AVAILABLE, _PYSIDE_IMPORT_ERROR


APP_NAME = "FC Auto Live BUY Control"


def main(argv: Sequence[str] | None = None, *, language: str | None = None) -> int:
    if not PYSIDE_AVAILABLE:
        print(f"PySide6 is required to launch {APP_NAME}: {_PYSIDE_IMPORT_ERROR}", file=sys.stderr)
        return 1

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    args = list(argv) if argv is not None else sys.argv
    app = QApplication.instance() or QApplication(args)
    icon_path = resolve_resource_path("assets/icons/icon_auto_full.ico")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    window = MainWindow()
    if icon_path.exists():
        window.setWindowIcon(QIcon(str(icon_path)))
    if language is not None:
        window.apply_language(language)
    window.setWindowTitle(APP_NAME)
    window.show()
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
