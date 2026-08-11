from __future__ import annotations


THEME_CHOICES = {"system", "dark", "light"}


def resolve_theme(theme: str) -> str:
    selected = (theme or "system").strip().lower()
    if selected == "dark":
        return "dark"
    if selected == "light":
        return "light"
    return "light"


def build_app_stylesheet(theme: str = "system") -> str:
    return _build_dark_stylesheet() if resolve_theme(theme) == "dark" else _build_light_stylesheet()


def _shared_qss() -> str:
    return """
    QWidget#runV2Page {
        min-width: 0;
    }

    QWidget#collapsibleCard {
        border-radius: 7px;
        min-width: 0;
    }

    QWidget#cardHeader {
        min-height: 30px;
        max-height: 34px;
        border-radius: 7px;
    }

    QToolButton#cardHeaderButton {
        border: 0;
        border-radius: 7px;
        min-height: 28px;
        padding: 2px 7px;
        font-weight: 700;
        text-align: left;
    }

    QLabel#cardHeaderSummary {
        padding-right: 7px;
        font-size: 11px;
    }

    QWidget#cardContent {
        padding: 8px;
        min-width: 0;
    }

    QToolButton#runLayoutMenuButton {
        min-width: 30px;
        max-width: 30px;
        min-height: 26px;
        max-height: 26px;
        text-align: center;
    }

    QLabel#keyValueLabel {
        font-weight: 600;
    }

    QLabel#keyValueValue {
        min-width: 0;
    }

    QLabel#statusBadge {
        border-radius: 5px;
        padding: 3px 6px;
        font-weight: 600;
    }

    QLabel#workflowStep {
        padding: 3px 2px;
    }

    QWidget[layoutMode="compact"] QPushButton {
        min-height: 24px;
        min-width: 0;
        padding: 3px 6px;
    }

    QWidget[layoutMode="compact"] QTabBar::tab {
        padding: 4px 6px;
        min-width: 34px;
        max-width: 58px;
    }

    QWidget[layoutMode="compact"] QGroupBox {
        margin-top: 10px;
        padding: 5px;
    }

    QWidget#criticalSafetyStrip {
        border-radius: 8px;
    }

    QToolButton {
        border-radius: 6px;
        min-height: 24px;
        min-width: 0;
        padding: 3px 6px;
        font-weight: 700;
        text-align: left;
    }

    QToolButton:focus {
        outline: none;
    }

    QTabWidget, QTabBar, QScrollArea, QWidget {
        min-width: 0;
    }

    QTabBar::tab {
        min-width: 0;
    }

    QLineEdit, QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox {
        min-height: 24px;
        min-width: 0;
    }

    QSpinBox, QDoubleSpinBox, QTimeEdit {
        max-width: 118px;
    }

    QSpinBox::up-button, QSpinBox::down-button,
    QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
    QTimeEdit::up-button, QTimeEdit::down-button {
        width: 14px;
    }

    QCheckBox {
        spacing: 5px;
    }

    QCheckBox::indicator {
        width: 18px;
        height: 18px;
        border-radius: 4px;
    }

    QTextEdit, QListWidget {
        min-width: 0;
    }
    """


def _build_dark_stylesheet() -> str:
    return """
    QWidget {
        background: #080b12;
        color: #f1f5f9;
        font-family: "Segoe UI";
        font-size: 12px;
    }

    QMainWindow, QScrollArea, QTabWidget::pane {
        background: #080b12;
        border: 0;
    }

    QGroupBox {
        background: #101622;
        border: 1px solid #253244;
        border-radius: 8px;
        margin-top: 14px;
        padding: 8px;
        font-weight: 600;
    }

    QGroupBox::title {
        subcontrol-origin: margin;
        left: 8px;
        padding: 0 4px;
        color: #f8fafc;
    }

    QLabel {
        background: transparent;
    }

    QWidget#collapsibleCard {
        background: #101622;
        border: 1px solid #253244;
    }

    QWidget#cardHeader, QToolButton#cardHeaderButton {
        background: #121a27;
        color: #f8fafc;
    }

    QToolButton#cardHeaderButton:hover {
        background: #192334;
    }

    QLabel#cardHeaderSummary {
        color: #a8b3c5;
    }

    QLabel#keyValueLabel {
        color: #a8b3c5;
    }

    QLabel#statusBadge {
        background: #1e293b;
        border: 1px solid #334155;
        color: #e2e8f0;
    }

    QLabel#adminWarningBanner {
        background: #3b2505;
        border: 1px solid #b7791f;
        border-radius: 6px;
        color: #ffdca8;
        padding: 8px;
    }

    QLabel#runSafetyLabel {
        color: #fca5a5;
        font-weight: 700;
    }

    QLabel#inlineWarningLabel {
        color: #fed7aa;
    }

    QLabel[class="chip"] {
        background: #1e293b;
        border: 1px solid #334155;
        border-radius: 6px;
        padding: 2px 5px;
        font-weight: 600;
    }

    QLabel[class="chipSuccess"] {
        background: #052e1a;
        border: 1px solid #15803d;
        border-radius: 6px;
        color: #bbf7d0;
        padding: 2px 5px;
        font-weight: 700;
    }

    QLabel[class="chipWarning"] {
        background: #3b2505;
        border: 1px solid #d97706;
        border-radius: 6px;
        color: #fed7aa;
        padding: 2px 5px;
        font-weight: 700;
    }

    QLabel[class="chipDanger"] {
        background: #3f1010;
        border: 1px solid #dc2626;
        border-radius: 6px;
        color: #fecaca;
        padding: 2px 5px;
        font-weight: 700;
    }

    QPushButton {
        background: #172033;
        border: 1px solid #334155;
        border-radius: 7px;
        color: #f8fafc;
        min-height: 28px;
        padding: 5px 8px;
    }

    QPushButton:hover {
        background: #1f2a3d;
        border-color: #64748b;
    }

    QPushButton:pressed {
        background: #0f172a;
    }

    QPushButton:disabled {
        background: #1f2937;
        border-color: #334155;
        color: #94a3b8;
    }

    QPushButton#primaryButton {
        background: #0f5132;
        border-color: #16a34a;
        color: #dcfce7;
        font-weight: 700;
    }

    QPushButton#dangerButton {
        background: #7f1d1d;
        border-color: #ef4444;
        color: #fee2e2;
        font-weight: 700;
    }

    QPushButton#secondaryButton {
        background: #0f172a;
        border-color: #475569;
    }

    QLineEdit, QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox, QTextEdit, QListWidget {
        background: #0b1220;
        border: 1px solid #253244;
        border-radius: 6px;
        color: #f8fafc;
        padding: 4px;
        selection-background-color: #2563eb;
    }

    QTextEdit, QListWidget {
        font-family: Consolas, "Cascadia Mono", monospace;
        font-size: 11px;
    }

    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus, QComboBox:focus,
    QTextEdit:focus, QListWidget:focus, QPushButton:focus, QCheckBox:focus {
        border: 1px solid #38bdf8;
        outline: none;
    }

    QTabBar::tab {
        background: #101622;
        border: 1px solid #253244;
        border-bottom: 0;
        border-top-left-radius: 7px;
        border-top-right-radius: 7px;
        color: #cbd5e1;
        padding: 7px 10px;
    }

    QTabBar::tab:selected {
        background: #172033;
        color: #ffffff;
    }

    QCheckBox::indicator {
        background: #0b1220;
        border: 1px solid #64748b;
    }

    QCheckBox::indicator:checked {
        background: #16a34a;
        border: 1px solid #86efac;
    }

    QCheckBox[attention="true"] {
        color: #fed7aa;
        font-weight: 700;
    }

    QScrollBar:vertical {
        background: #080b12;
        width: 10px;
    }

    QScrollBar::handle:vertical {
        background: #334155;
        border-radius: 5px;
        min-height: 24px;
    }
    """ + _shared_qss()


def _build_light_stylesheet() -> str:
    return """
    QWidget {
        background: #f4f7fb;
        color: #0f172a;
        font-family: "Segoe UI";
        font-size: 12px;
    }

    QMainWindow, QScrollArea, QTabWidget::pane {
        background: #f4f7fb;
        border: 0;
    }

    QGroupBox {
        background: #ffffff;
        border: 1px solid #d6dde8;
        border-radius: 8px;
        margin-top: 12px;
        padding: 7px;
        font-weight: 600;
    }

    QGroupBox::title {
        subcontrol-origin: margin;
        left: 8px;
        padding: 0 4px;
        color: #0f172a;
    }

    QLabel {
        background: transparent;
        color: #0f172a;
    }

    QWidget#collapsibleCard {
        background: #ffffff;
        border: 1px solid #d6dde8;
    }

    QWidget#cardHeader, QToolButton#cardHeaderButton {
        background: #ffffff;
        color: #0f172a;
    }

    QToolButton#cardHeaderButton:hover {
        background: #f1f5f9;
    }

    QLabel#cardHeaderSummary {
        color: #64748b;
    }

    QLabel#keyValueLabel {
        color: #64748b;
    }

    QLabel#statusBadge {
        background: #eef2f7;
        border: 1px solid #cbd5e1;
        color: #1e293b;
    }

    QLabel#adminWarningBanner {
        background: #fff7ed;
        border: 1px solid #f59e0b;
        border-radius: 6px;
        color: #7c2d12;
        padding: 7px;
    }

    QLabel#runSafetyLabel {
        color: #b91c1c;
        font-weight: 700;
    }

    QLabel#inlineWarningLabel {
        color: #92400e;
    }

    QLabel[class="chip"] {
        background: #eef2f7;
        border: 1px solid #cbd5e1;
        border-radius: 6px;
        color: #1e293b;
        padding: 2px 5px;
        font-weight: 600;
    }

    QLabel[class="chipSuccess"] {
        background: #dcfce7;
        border: 1px solid #16a34a;
        border-radius: 6px;
        color: #14532d;
        padding: 2px 5px;
        font-weight: 700;
    }

    QLabel[class="chipWarning"] {
        background: #fef3c7;
        border: 1px solid #d97706;
        border-radius: 6px;
        color: #78350f;
        padding: 2px 5px;
        font-weight: 700;
    }

    QLabel[class="chipDanger"] {
        background: #fee2e2;
        border: 1px solid #dc2626;
        border-radius: 6px;
        color: #7f1d1d;
        padding: 2px 5px;
        font-weight: 700;
    }

    QPushButton {
        background: #ffffff;
        border: 1px solid #cbd5e1;
        border-radius: 7px;
        color: #0f172a;
        min-height: 27px;
        padding: 4px 8px;
    }

    QPushButton:hover {
        background: #f1f5f9;
        border-color: #64748b;
    }

    QPushButton:pressed {
        background: #e2e8f0;
    }

    QPushButton:disabled {
        background: #f1f5f9;
        border-color: #e2e8f0;
        color: #64748b;
    }

    QPushButton#primaryButton {
        background: #047857;
        border-color: #047857;
        color: #ffffff;
        font-weight: 700;
    }

    QPushButton#dangerButton {
        background: #dc2626;
        border-color: #b91c1c;
        color: #ffffff;
        font-weight: 700;
    }

    QPushButton#secondaryButton {
        background: #f8fafc;
        border-color: #94a3b8;
    }

    QLineEdit, QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox, QTextEdit, QListWidget {
        background: #ffffff;
        border: 1px solid #cbd5e1;
        border-radius: 6px;
        color: #0f172a;
        padding: 4px;
        selection-background-color: #2563eb;
        selection-color: #ffffff;
    }

    QTextEdit, QListWidget {
        font-family: Consolas, "Cascadia Mono", monospace;
        font-size: 11px;
    }

    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus, QComboBox:focus,
    QTextEdit:focus, QListWidget:focus, QPushButton:focus, QCheckBox:focus, QToolButton:focus {
        border: 1px solid #2563eb;
        outline: none;
    }

    QTabBar::tab {
        background: #e2e8f0;
        border: 1px solid #cbd5e1;
        border-bottom: 0;
        border-top-left-radius: 7px;
        border-top-right-radius: 7px;
        color: #334155;
        padding: 6px 8px;
    }

    QTabBar::tab:selected {
        background: #ffffff;
        color: #0f172a;
    }

    QToolButton {
        background: #ffffff;
        border: 1px solid #d6dde8;
        color: #0f172a;
    }

    QToolButton:hover {
        background: #f1f5f9;
    }

    QCheckBox::indicator {
        background: #ffffff;
        border: 1px solid #94a3b8;
    }

    QCheckBox::indicator:checked {
        background: #047857;
        border: 1px solid #047857;
    }

    QCheckBox[attention="true"] {
        color: #b45309;
        font-weight: 700;
    }

    QScrollBar:vertical {
        background: #f4f7fb;
        width: 10px;
    }

    QScrollBar::handle:vertical {
        background: #cbd5e1;
        border-radius: 5px;
        min-height: 24px;
    }
    """ + _shared_qss()
