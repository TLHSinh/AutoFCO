from __future__ import annotations

from dataclasses import dataclass


THEME_IDS: tuple[str, ...] = (
    "soft_light",
    "graphite_dark",
)
THEME_CHOICES = set(THEME_IDS)
THEME_ALIASES = {
    "system": "soft_light",
    "light": "soft_light",
    "dark": "graphite_dark",
    "warm_gray": "soft_light",
    "midnight_blue": "graphite_dark",
    "forest_teal": "graphite_dark",
}
DARK_THEME_IDS = {"graphite_dark"}


@dataclass(frozen=True, slots=True)
class UiMetrics:
    """Shared desktop density tokens for the PySide6 presentation layer."""

    space_xs: int = 4
    space_sm: int = 8
    space_md: int = 12
    space_lg: int = 16
    space_xl: int = 24
    font_page: int = 18
    font_section: int = 14
    font_body: int = 13
    font_secondary: int = 12
    font_caption: int = 11
    control_height: int = 32
    card_header_height: int = 36


@dataclass(frozen=True, slots=True)
class ThemeTokens:
    app_bg: str
    surface: str
    surface_alt: str
    surface_hover: str
    border: str
    border_strong: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_pressed: str
    focus: str
    running: str
    running_bg: str
    success: str
    success_bg: str
    success_border: str
    warning: str
    warning_bg: str
    warning_border: str
    danger: str
    danger_bg: str
    danger_border: str
    input_bg: str
    input_border: str
    disabled_bg: str
    disabled_text: str
    selection_bg: str
    selection_text: str
    button_bg: str
    button_hover: str
    button_pressed: str
    primary_text: str
    danger_text: str
    scrollbar_bg: str
    scrollbar_handle: str
    tooltip_bg: str
    tooltip_text: str


UI_METRICS = UiMetrics()


_LIGHT_SEMANTICS = {
    "running": "#1D4ED8",
    "running_bg": "#DBEAFE",
    "success": "#15803D",
    "success_bg": "#DCFCE7",
    "success_border": "#16A34A",
    "warning": "#B45309",
    "warning_bg": "#FEF3C7",
    "warning_border": "#D97706",
    "danger": "#B91C1C",
    "danger_bg": "#FEE2E2",
    "danger_border": "#DC2626",
    "danger_text": "#FFFFFF",
}

_DARK_SEMANTICS = {
    "running": "#7CB0FF",
    "running_bg": "#17345A",
    "success": "#4ADE80",
    "success_bg": "#073D23",
    "success_border": "#22C55E",
    "warning": "#FBBF24",
    "warning_bg": "#3A2A08",
    "warning_border": "#D97706",
    "danger": "#DC2626",
    "danger_bg": "#461818",
    "danger_border": "#EF4444",
    "danger_text": "#FFFFFF",
}


def _tokens(**values: str) -> ThemeTokens:
    return ThemeTokens(**values)


THEME_TOKENS: dict[str, ThemeTokens] = {
    "soft_light": _tokens(
        app_bg="#F3F5F7",
        surface="#FFFFFF",
        surface_alt="#F7F9FB",
        surface_hover="#EEF2F6",
        border="#D5DCE5",
        border_strong="#AEB9C6",
        text_primary="#17202A",
        text_secondary="#3C4856",
        text_muted="#667382",
        accent="#2563EB",
        accent_hover="#1D4ED8",
        accent_pressed="#1E40AF",
        focus="#3B82F6",
        input_bg="#FBFCFD",
        input_border="#B8C3CF",
        disabled_bg="#E8EDF2",
        disabled_text="#6B7785",
        selection_bg="#DEF39E",
        selection_text="#111820",
        button_bg="#F8FAFC",
        button_hover="#EEF2F6",
        button_pressed="#E2E8F0",
        primary_text="#FFFFFF",
        scrollbar_bg="#E8EDF2",
        scrollbar_handle="#9AA7B5",
        tooltip_bg="#172033",
        tooltip_text="#F9FBFC",
        **_LIGHT_SEMANTICS,
    ),
    "graphite_dark": _tokens(
        app_bg="#14181E",
        surface="#1C222B",
        surface_alt="#232B35",
        surface_hover="#2B3541",
        border="#34404D",
        border_strong="#465464",
        text_primary="#EEF2F6",
        text_secondary="#B7C0CA",
        text_muted="#8793A1",
        accent="#5B8DEF",
        accent_hover="#74A2FF",
        accent_pressed="#3F74D8",
        focus="#77A7FF",
        input_bg="#171D24",
        input_border="#3A4654",
        disabled_bg="#202832",
        disabled_text="#7C8794",
        selection_bg="#274C77",
        selection_text="#F8FAFC",
        button_bg="#232B35",
        button_hover="#2B3541",
        button_pressed="#18202A",
        primary_text="#FFFFFF",
        scrollbar_bg="#14181E",
        scrollbar_handle="#465464",
        tooltip_bg="#EEF2F6",
        tooltip_text="#14181E",
        **_DARK_SEMANTICS,
    ),
}


def normalize_theme_id(theme: str) -> str:
    selected = (theme or "soft_light").strip().lower()
    selected = THEME_ALIASES.get(selected, selected)
    return selected if selected in THEME_CHOICES else "soft_light"


def resolve_theme(theme: str) -> str:
    return normalize_theme_id(theme)


def is_dark_theme(theme: str) -> bool:
    return resolve_theme(theme) in DARK_THEME_IDS


def theme_tokens(theme: str = "system") -> ThemeTokens:
    return THEME_TOKENS[resolve_theme(theme)]


def theme_display_ids() -> tuple[str, ...]:
    return THEME_IDS


def build_theme_preview_stylesheet(theme: str = "system") -> str:
    tokens = theme_tokens(theme)
    return f"""
    QWidget#themePreviewCard {{
        background: {tokens.surface};
        border: 1px solid {tokens.border};
        border-radius: 7px;
    }}
    QLabel#themePreviewTitle {{
        color: {tokens.text_primary};
        font-weight: 700;
    }}
    QLabel#themePreviewCaption {{
        color: {tokens.text_secondary};
    }}
    QLabel#themeSwatchBg {{ background: {tokens.app_bg}; border: 1px solid {tokens.border}; border-radius: 4px; }}
    QLabel#themeSwatchSurface {{ background: {tokens.surface_alt}; border: 1px solid {tokens.border}; border-radius: 4px; }}
    QLabel#themeSwatchAccent {{ background: {tokens.accent}; border: 1px solid {tokens.accent_hover}; border-radius: 4px; }}
    QLabel#themeSwatchSuccess {{ background: {tokens.success_bg}; border: 1px solid {tokens.success_border}; border-radius: 4px; }}
    QLabel#themeSwatchWarning {{ background: {tokens.warning_bg}; border: 1px solid {tokens.warning_border}; border-radius: 4px; }}
    QLabel#themeSwatchDanger {{ background: {tokens.danger_bg}; border: 1px solid {tokens.danger_border}; border-radius: 4px; }}
    """


def build_app_stylesheet(theme: str = "system") -> str:
    return _build_stylesheet(theme_tokens(theme))


def _build_stylesheet(t: ThemeTokens) -> str:
    is_soft_light = t == THEME_TOKENS["soft_light"]
    stylesheet = """
    QWidget {
        background: __APP_BG__;
        color: __TEXT_PRIMARY__;
        font-family: "Segoe UI";
        font-size: __BODY_FONT__px;
        font-weight: __BODY_WEIGHT__;
    }

    QMainWindow, QScrollArea, QTabWidget::pane {
        background: __APP_BG__;
        border: 0;
    }

    QGroupBox {
        background: __SURFACE__;
        border: 1px solid __BORDER__;
        border-radius: 8px;
        margin-top: 12px;
        padding: 7px;
        font-weight: 600;
    }

    QGroupBox::title {
        subcontrol-origin: margin;
        left: 8px;
        padding: 0 4px;
        color: __TEXT_PRIMARY__;
    }

    QLabel {
        background: transparent;
        color: __TEXT_PRIMARY__;
    }

    QWidget#appHeader {
        background: __SURFACE__;
        border: 1px solid __BORDER__;
        border-radius: 6px;
    }

    QLabel#appTitle, QLabel#pageTitle {
        color: __TEXT_PRIMARY__;
        font-size: __PAGE_FONT__px;
        font-weight: 800;
    }

    QLabel#appSubtitle, QLabel#pageSubtitle {
        color: __TEXT_MUTED__;
        font-size: __CAPTION_FONT__px;
        font-weight: __SECONDARY_WEIGHT__;
    }

    QLabel#headerChip, QLabel#workspaceChip {
        background: __SURFACE_ALT__;
        border: 1px solid __BORDER__;
        border-radius: 6px;
        color: __TEXT_SECONDARY__;
        font-size: __CAPTION_FONT__px;
        font-weight: 700;
        padding: 3px 7px;
        min-height: 20px;
    }

    QLabel#headerChip[tone="success"], QLabel#workspaceChip[tone="success"] {
        background: __SUCCESS_BG__;
        border-color: __SUCCESS_BORDER__;
        color: __SUCCESS__;
    }

    QLabel#headerChip[tone="warning"], QLabel#workspaceChip[tone="warning"],
    QLabel#workspaceChip[tone="preparing"], QLabel#workspaceChip[tone="stopping"] {
        background: __WARNING_BG__;
        border-color: __WARNING_BORDER__;
        color: __WARNING__;
    }

    QLabel#headerChip[tone="danger"], QLabel#workspaceChip[tone="danger"],
    QLabel#workspaceChip[tone="error"] {
        background: __DANGER_BG__;
        border-color: __DANGER_BORDER__;
        color: __DANGER__;
    }

    QLabel#workspaceChip[tone="executing"], QLabel#workspaceChip[tone="monitor"] {
        background: __RUNNING_BG__;
        border-color: __FOCUS__;
        color: __RUNNING__;
    }

    QWidget#runWorkspace, QWidget#runHeader {
        min-width: 0;
    }

    QTextEdit#runLogConsole {
        background: __INPUT_BG__;
        border: 1px solid __INPUT_BORDER__;
        border-radius: 6px;
        color: __TEXT_PRIMARY__;
        font-family: "Cascadia Mono", "Consolas";
        font-size: __CAPTION_FONT__px;
        padding: 6px;
        selection-background-color: __SELECTION_BG__;
        selection-color: __SELECTION_TEXT__;
    }

    QWidget#runV2Page {
        min-width: 0;
    }

    QWidget#collapsibleCard {
        background: __SURFACE__;
        border: 1px solid __BORDER__;
        border-radius: 6px;
        min-width: 0;
    }

    QWidget#cardHeader, QToolButton#cardHeaderButton {
        background: __SURFACE_ALT__;
        color: __TEXT_PRIMARY__;
    }

    QWidget#cardHeader {
        min-height: __CARD_HEADER_HEIGHT__px;
        max-height: __CARD_HEADER_HEIGHT__px;
        border-radius: 6px;
    }

    QToolButton#cardHeaderButton {
        border: 0;
        border-radius: 6px;
        min-height: __CONTROL_HEIGHT__px;
        padding: 2px 8px;
        font-size: __SECTION_FONT__px;
        font-weight: 700;
        text-align: left;
    }

    QToolButton#cardHeaderButton:hover {
        background: __SURFACE_HOVER__;
    }

    QLabel#cardHeaderSummary {
        color: __TEXT_MUTED__;
        padding-right: 7px;
        font-size: __CAPTION_FONT__px;
        font-weight: __SECONDARY_WEIGHT__;
    }

    QLabel#cardHeaderSummary[summaryTone="success"] { color: __SUCCESS__; font-weight: 700; }
    QLabel#cardHeaderSummary[summaryTone="warning"] { color: __WARNING__; font-weight: 700; }
    QLabel#cardHeaderSummary[summaryTone="danger"] { color: __DANGER__; font-weight: 700; }
    QLabel#cardHeaderSummary[summaryTone="running"] { color: __RUNNING__; font-weight: 700; }

    QWidget#cardContent {
        padding: __SPACE_SM__px;
        min-width: 0;
    }

    QLabel#groupCaption {
        color: __TEXT_MUTED__;
        font-size: __CAPTION_FONT__px;
        font-weight: 700;
        padding-top: __SPACE_XS__px;
    }

    QLabel#nextActionHelper {
        background: __SURFACE_ALT__;
        border: 1px solid __BORDER__;
        border-radius: 6px;
        padding: 6px 8px;
        font-size: __SECONDARY_FONT__px;
        font-weight: 600;
    }

    QLabel#nextActionHelper[state="success"] { color: __SUCCESS__; border-color: __SUCCESS_BORDER__; }
    QLabel#nextActionHelper[state="warning"] { color: __WARNING__; border-color: __WARNING_BORDER__; }
    QLabel#nextActionHelper[state="running"] { color: __RUNNING__; border-color: __FOCUS__; }

    QLabel#runtimeIndicator {
        background: __SURFACE_ALT__;
        border: 1px solid __BORDER_STRONG__;
        border-radius: 7px;
        color: __TEXT_PRIMARY__;
        font-weight: 800;
        padding: 4px 9px;
        min-height: 22px;
        max-height: 28px;
        min-width: 0;
    }

    QLabel#runtimeIndicator[state="preparing"],
    QLabel#runtimeIndicator[state="warning"],
    QLabel#runtimeIndicator[state="stopping"] {
        background: __WARNING_BG__;
        border-color: __WARNING_BORDER__;
        color: __WARNING__;
    }

    QLabel#runtimeIndicator[state="executing"],
    QLabel#runtimeIndicator[state="monitor"] {
        background: __RUNNING_BG__;
        border-color: __FOCUS__;
        color: __RUNNING__;
    }

    QLabel#runtimeIndicator[state="success"] {
        background: __SUCCESS_BG__;
        border-color: __SUCCESS_BORDER__;
        color: __SUCCESS__;
    }

    QLabel#runtimeIndicator[state="error"] {
        background: __DANGER_BG__;
        border-color: __DANGER_BORDER__;
        color: __DANGER__;
    }

    QLabel#inlineStateBadge {
        background: __SURFACE_ALT__;
        border: 1px solid __BORDER__;
        border-radius: 5px;
        padding: 3px 7px;
        font-weight: 700;
        max-width: 132px;
    }

    QWidget#acknowledgementRow {
        background: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        min-height: 38px;
    }

    QWidget#acknowledgementRow[attention="true"] {
        border: 1px solid __DANGER_BORDER__;
    }

    QLabel#executeInlineWarning {
        color: __DANGER__;
        font-weight: 700;
        padding: 4px 0;
    }

    QLabel#workflowStep[state="complete"] { color: __SUCCESS__; font-weight: 700; }
    QLabel#workflowStep[state="recommended"] { color: __ACCENT__; font-weight: 700; }
    QLabel#workflowStep[state="warning"] { color: __WARNING__; font-weight: 700; }
    QLabel#workflowStep[state="failed"] { color: __DANGER__; font-weight: 700; }

    QLabel#keyValueLabel {
        color: __TEXT_SECONDARY__;
        font-weight: 600;
    }

    QLabel#keyValueValue {
        min-width: 0;
        font-weight: __VALUE_WEIGHT__;
    }

    QLabel#keyValueValue[statusTone="success"] { color: __SUCCESS__; font-weight: 700; }
    QLabel#keyValueValue[statusTone="warning"] { color: __WARNING__; font-weight: 700; }
    QLabel#keyValueValue[statusTone="danger"] { color: __DANGER__; font-weight: 700; }
    QLabel#keyValueValue[statusTone="running"] { color: __RUNNING__; font-weight: 700; }

    QLabel#statusBadge {
        background: __SURFACE_ALT__;
        border: 1px solid __BORDER__;
        border-radius: 5px;
        color: __TEXT_PRIMARY__;
        padding: 3px 6px;
        font-weight: 600;
    }

    QLabel#workflowStep {
        padding: 3px 2px;
    }

    QLabel#adminWarningBanner {
        background: __WARNING_BG__;
        border: 1px solid __WARNING_BORDER__;
        border-radius: 6px;
        color: __WARNING__;
        padding: 7px;
    }

    QLabel#runSafetyLabel {
        color: __DANGER__;
        font-weight: 700;
    }

    QLabel#inlineWarningLabel {
        color: __WARNING__;
    }

    QLabel[class="chip"] {
        background: __SURFACE_ALT__;
        border: 1px solid __BORDER__;
        border-radius: 6px;
        color: __TEXT_PRIMARY__;
        padding: 2px 5px;
        font-weight: 600;
    }

    QLabel[class="chipSuccess"] {
        background: __SUCCESS_BG__;
        border: 1px solid __SUCCESS_BORDER__;
        border-radius: 6px;
        color: __SUCCESS__;
        padding: 2px 5px;
        font-weight: 700;
    }

    QLabel[class="chipWarning"] {
        background: __WARNING_BG__;
        border: 1px solid __WARNING_BORDER__;
        border-radius: 6px;
        color: __WARNING__;
        padding: 2px 5px;
        font-weight: 700;
    }

    QLabel[class="chipDanger"] {
        background: __DANGER_BG__;
        border: 1px solid __DANGER_BORDER__;
        border-radius: 6px;
        color: __DANGER__;
        padding: 2px 5px;
        font-weight: 700;
    }

    QPushButton {
        background: __BUTTON_BG__;
        border: 1px solid __BORDER__;
        border-radius: 6px;
        color: __TEXT_PRIMARY__;
        min-height: 28px;
        padding: 5px 8px;
        font-weight: __CONTROL_WEIGHT__;
    }

    QPushButton:hover {
        background: __BUTTON_HOVER__;
        border-color: __BORDER_STRONG__;
    }

    QPushButton:pressed {
        background: __BUTTON_PRESSED__;
    }

    QPushButton:disabled {
        background: __DISABLED_BG__;
        border-color: __BORDER__;
        color: __DISABLED_TEXT__;
    }

    QPushButton#primaryButton {
        background: __ACCENT__;
        border-color: __ACCENT_HOVER__;
        color: __PRIMARY_TEXT__;
        font-weight: 700;
    }

    QPushButton#primaryButton:hover {
        background: __ACCENT_HOVER__;
    }

    QPushButton#dangerButton, QPushButton#emergencyButton {
        background: __DANGER__;
        border: 2px solid __DANGER_BORDER__;
        color: __DANGER_TEXT__;
        font-weight: 800;
    }

    QPushButton#dangerButton:hover, QPushButton#emergencyButton:hover {
        background: __DANGER_BORDER__;
        color: __DANGER_TEXT__;
    }

    QPushButton#secondaryButton {
        background: __SURFACE_ALT__;
        border-color: __BORDER_STRONG__;
    }

    QPushButton#secondaryButton:checked {
        background: __ACCENT__;
        border-color: __ACCENT_HOVER__;
        color: __PRIMARY_TEXT__;
    }

    QPushButton[runtimeState="preparing"] {
        background: __WARNING_BG__;
        border: 2px solid __WARNING_BORDER__;
        color: __WARNING__;
        font-weight: 800;
    }

    QPushButton[runtimeState="executing"] {
        background: __SUCCESS__;
        border: 2px solid __SUCCESS_BORDER__;
        color: __PRIMARY_TEXT__;
        font-weight: 800;
    }

    QPushButton[runtimeState="monitor"] {
        background: __ACCENT__;
        border: 2px solid __ACCENT_HOVER__;
        color: __PRIMARY_TEXT__;
        font-weight: 800;
    }

    QToolButton {
        background: __SURFACE__;
        border: 1px solid __BORDER__;
        border-radius: 6px;
        color: __TEXT_PRIMARY__;
        min-height: 24px;
        min-width: 0;
        padding: 3px 6px;
        font-weight: 700;
        text-align: left;
    }

    QToolButton:hover {
        background: __SURFACE_HOVER__;
    }

    QToolButton#runLayoutMenuButton {
        min-width: 0;
        min-height: 26px;
        max-height: 26px;
        text-align: center;
    }

    QToolButton:focus {
        outline: none;
    }

    QPushButton {
        min-height: __CONTROL_HEIGHT__px;
    }

    QLineEdit, QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox, QTextEdit, QListWidget,
    QTableWidget, QTableView, QPlainTextEdit {
        background: __INPUT_BG__;
        border: 1px solid __INPUT_BORDER__;
        border-radius: 6px;
        color: __TEXT_PRIMARY__;
        padding: 4px;
        selection-background-color: __SELECTION_BG__;
        selection-color: __SELECTION_TEXT__;
        font-weight: __CONTROL_WEIGHT__;
    }

    QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QTimeEdit:hover, QComboBox:hover {
        border-color: __BORDER_STRONG__;
    }

    QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled,
    QTimeEdit:disabled, QComboBox:disabled {
        background: __DISABLED_BG__;
        border-color: __BORDER__;
        color: __DISABLED_TEXT__;
    }

    QLineEdit[validationState="error"], QSpinBox[validationState="error"],
    QDoubleSpinBox[validationState="error"], QTimeEdit[validationState="error"] {
        border: 2px solid __DANGER_BORDER__;
    }

    QTextEdit, QListWidget, QPlainTextEdit {
        font-family: Consolas, "Cascadia Mono", monospace;
        font-size: __CAPTION_FONT__px;
    }

    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus, QComboBox:focus,
    QTextEdit:focus, QListWidget:focus, QPlainTextEdit:focus, QTableWidget:focus,
    QTableView:focus, QPushButton:focus, QCheckBox:focus, QToolButton:focus {
        border: 1px solid __FOCUS__;
        outline: none;
    }

    QTabWidget, QTabBar, QScrollArea, QWidget {
        min-width: 0;
    }

    QTabBar::tab {
        background: __SURFACE_ALT__;
        border: 1px solid __BORDER__;
        border-bottom: 0;
        border-top-left-radius: 5px;
        border-top-right-radius: 5px;
        color: __TEXT_SECONDARY__;
        min-width: 0;
        padding: 6px 8px;
        font-weight: __CONTROL_WEIGHT__;
    }

    QTabBar::tab:selected {
        background: __SURFACE__;
        color: __TEXT_PRIMARY__;
        border-bottom: 2px solid __ACCENT__;
    }

    QTabBar::tab:hover {
        background: __SURFACE_HOVER__;
    }

    QHeaderView::section {
        background: __SURFACE_ALT__;
        border: 1px solid __BORDER__;
        color: __TEXT_PRIMARY__;
        padding: 4px 6px;
        font-weight: 700;
    }

    QTableWidget::item, QTableView::item {
        border-bottom: 1px solid __BORDER__;
    }

    QTableWidget::item:selected, QTableView::item:selected {
        background: __SELECTION_BG__;
        color: __SELECTION_TEXT__;
    }

    QCheckBox {
        spacing: 3px;
        color: __TEXT_PRIMARY__;
        font-weight: __BODY_WEIGHT__;
    }

    QCheckBox::indicator {
        width: 18px;
        height: 18px;
    }

    QCheckBox:checked {
        color: __TEXT_PRIMARY__;
        font-weight: 600;
    }

    QCheckBox:disabled {
        color: __DISABLED_TEXT__;
    }

    QCheckBox[attention="true"] {
        color: __WARNING__;
        font-weight: 700;
    }

    QMenu {
        background: __SURFACE__;
        border: 1px solid __BORDER_STRONG__;
        color: __TEXT_PRIMARY__;
    }

    QMenu::item:selected {
        background: __SELECTION_BG__;
        color: __SELECTION_TEXT__;
    }

    QToolTip {
        background: __TOOLTIP_BG__;
        border: 1px solid __BORDER_STRONG__;
        color: __TOOLTIP_TEXT__;
        padding: 5px;
    }

    QScrollBar:vertical {
        background: __SCROLLBAR_BG__;
        width: 10px;
    }

    QScrollBar::handle:vertical {
        background: __SCROLLBAR_HANDLE__;
        border-radius: 5px;
        min-height: 24px;
    }

    QScrollBar:horizontal {
        background: __SCROLLBAR_BG__;
        height: 10px;
    }

    QScrollBar::handle:horizontal {
        background: __SCROLLBAR_HANDLE__;
        border-radius: 5px;
        min-width: 24px;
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

    QLineEdit, QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox {
        min-height: __CONTROL_HEIGHT__px;
        max-height: __CONTROL_HEIGHT__px;
        min-width: 0;
        font-size: __BODY_FONT__px;
    }

    QSpinBox, QDoubleSpinBox, QTimeEdit {
        max-width: 118px;
    }

    QSpinBox::up-button, QSpinBox::down-button,
    QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
    QTimeEdit::up-button, QTimeEdit::down-button {
        background: __SURFACE_ALT__;
        border-left: 1px solid __INPUT_BORDER__;
        width: 24px;
    }

    QSpinBox::up-button, QDoubleSpinBox::up-button, QTimeEdit::up-button {
        border-top-right-radius: 5px;
        border-bottom: 1px solid __INPUT_BORDER__;
    }

    QSpinBox::down-button, QDoubleSpinBox::down-button, QTimeEdit::down-button {
        border-bottom-right-radius: 5px;
    }

    QSpinBox::up-button:hover, QSpinBox::down-button:hover,
    QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover,
    QTimeEdit::up-button:hover, QTimeEdit::down-button:hover {
        background: __SURFACE_HOVER__;
    }

    QSpinBox::up-button:pressed, QSpinBox::down-button:pressed,
    QDoubleSpinBox::up-button:pressed, QDoubleSpinBox::down-button:pressed,
    QTimeEdit::up-button:pressed, QTimeEdit::down-button:pressed {
        background: __BUTTON_PRESSED__;
    }

    QLabel#settingInfoLabel {
        color: __TEXT_SECONDARY__;
    }

    QLabel#fieldHint {
        color: __TEXT_MUTED__;
        font-size: 11px;
        padding: 1px 0 3px 0;
    }

    QLabel#advancedGroupTitle {
        color: __TEXT_PRIMARY__;
        font-weight: 800;
        padding-top: 7px;
        padding-bottom: 2px;
        border-bottom: 1px solid __BORDER__;
    }

    QLabel#advancedWarning {
        background: __WARNING_BG__;
        border: 1px solid __WARNING_BORDER__;
        border-radius: 6px;
        color: __WARNING__;
        padding: 6px;
    }

    QTextEdit, QListWidget, QTableWidget, QTableView {
        min-width: 0;
    }
    """
    replacements = {
        "__APP_BG__": t.app_bg,
        "__SURFACE__": t.surface,
        "__SURFACE_ALT__": t.surface_alt,
        "__SURFACE_HOVER__": t.surface_hover,
        "__BORDER__": t.border,
        "__BORDER_STRONG__": t.border_strong,
        "__TEXT_PRIMARY__": t.text_primary,
        "__TEXT_SECONDARY__": t.text_secondary,
        "__TEXT_MUTED__": t.text_muted,
        "__ACCENT__": t.accent,
        "__ACCENT_HOVER__": t.accent_hover,
        "__ACCENT_PRESSED__": t.accent_pressed,
        "__FOCUS__": t.focus,
        "__RUNNING__": t.running,
        "__RUNNING_BG__": t.running_bg,
        "__SUCCESS__": t.success,
        "__SUCCESS_BG__": t.success_bg,
        "__SUCCESS_BORDER__": t.success_border,
        "__WARNING__": t.warning,
        "__WARNING_BG__": t.warning_bg,
        "__WARNING_BORDER__": t.warning_border,
        "__DANGER__": t.danger,
        "__DANGER_BG__": t.danger_bg,
        "__DANGER_BORDER__": t.danger_border,
        "__DANGER_TEXT__": t.danger_text,
        "__INPUT_BG__": t.input_bg,
        "__INPUT_BORDER__": t.input_border,
        "__DISABLED_BG__": t.disabled_bg,
        "__DISABLED_TEXT__": t.disabled_text,
        "__SELECTION_BG__": t.selection_bg,
        "__SELECTION_TEXT__": t.selection_text,
        "__BUTTON_BG__": t.button_bg,
        "__BUTTON_HOVER__": t.button_hover,
        "__BUTTON_PRESSED__": t.button_pressed,
        "__PRIMARY_TEXT__": t.primary_text,
        "__SCROLLBAR_BG__": t.scrollbar_bg,
        "__SCROLLBAR_HANDLE__": t.scrollbar_handle,
        "__TOOLTIP_BG__": t.tooltip_bg,
        "__TOOLTIP_TEXT__": t.tooltip_text,
        "__BODY_WEIGHT__": "400",
        "__SECONDARY_WEIGHT__": "500" if is_soft_light else "400",
        "__VALUE_WEIGHT__": "600" if is_soft_light else "400",
        "__CONTROL_WEIGHT__": "600" if is_soft_light else "500",
        "__SPACE_XS__": str(UI_METRICS.space_xs),
        "__SPACE_SM__": str(UI_METRICS.space_sm),
        "__BODY_FONT__": str(UI_METRICS.font_body),
        "__SECONDARY_FONT__": str(UI_METRICS.font_secondary),
        "__CAPTION_FONT__": str(UI_METRICS.font_caption),
        "__PAGE_FONT__": str(UI_METRICS.font_page),
        "__SECTION_FONT__": str(UI_METRICS.font_section),
        "__CONTROL_HEIGHT__": str(UI_METRICS.control_height),
        "__CARD_HEADER_HEIGHT__": str(UI_METRICS.card_header_height),
    }
    for token, value in replacements.items():
        stylesheet = stylesheet.replace(token, value)
    return stylesheet


def contrast_ratio(foreground: str, background: str) -> float:
    def channel(value: int) -> float:
        normalized = value / 255
        return normalized / 12.92 if normalized <= 0.03928 else ((normalized + 0.055) / 1.055) ** 2.4

    def luminance(hex_color: str) -> float:
        clean = hex_color.strip().lstrip("#")
        if len(clean) != 6:
            raise ValueError("Color must be a #RRGGBB value.")
        red = channel(int(clean[0:2], 16))
        green = channel(int(clean[2:4], 16))
        blue = channel(int(clean[4:6], 16))
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    first = luminance(foreground)
    second = luminance(background)
    light, dark = max(first, second), min(first, second)
    return (light + 0.05) / (dark + 0.05)
