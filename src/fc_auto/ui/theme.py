from __future__ import annotations

from dataclasses import dataclass


THEME_IDS: tuple[str, ...] = (
    "system",
    "soft_light",
    "graphite_dark",
    "midnight_blue",
    "warm_gray",
    "forest_teal",
)
THEME_CHOICES = set(THEME_IDS)
THEME_ALIASES = {
    "light": "soft_light",
    "dark": "graphite_dark",
}
DARK_THEME_IDS = {"graphite_dark", "midnight_blue", "forest_teal"}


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
    control_height: int = 35
    card_header_height: int = 39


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
        app_bg="#EEF2F6",
        surface="#F9FBFC",
        surface_alt="#F3F6F9",
        surface_hover="#E9EEF4",
        border="#D1D8E0",
        border_strong="#B8C2CC",
        text_primary="#18212B",
        text_secondary="#465463",
        text_muted="#6B7785",
        accent="#2563EB",
        accent_hover="#1D4ED8",
        accent_pressed="#1E40AF",
        focus="#3B82F6",
        input_bg="#FFFFFF",
        input_border="#C7D0DA",
        disabled_bg="#E7ECF2",
        disabled_text="#7A8694",
        selection_bg="#DBEAFE",
        selection_text="#172033",
        button_bg="#F9FBFC",
        button_hover="#E9EEF4",
        button_pressed="#DDE6F0",
        primary_text="#FFFFFF",
        scrollbar_bg="#E3E9F0",
        scrollbar_handle="#AAB6C4",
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
    "midnight_blue": _tokens(
        app_bg="#0F1724",
        surface="#162235",
        surface_alt="#1C2B42",
        surface_hover="#243651",
        border="#304661",
        border_strong="#405B78",
        text_primary="#EEF5FC",
        text_secondary="#B8C7D9",
        text_muted="#8194AA",
        accent="#4C8DFF",
        accent_hover="#6AA0FF",
        accent_pressed="#356FD6",
        focus="#7CB0FF",
        input_bg="#111D2D",
        input_border="#334B68",
        disabled_bg="#1A2638",
        disabled_text="#7D8EA3",
        selection_bg="#234D82",
        selection_text="#F4F8FC",
        button_bg="#1C2B42",
        button_hover="#243651",
        button_pressed="#122038",
        primary_text="#FFFFFF",
        scrollbar_bg="#0F1724",
        scrollbar_handle="#405B78",
        tooltip_bg="#EEF5FC",
        tooltip_text="#0F1724",
        **_DARK_SEMANTICS,
    ),
    "warm_gray": _tokens(
        app_bg="#F1EEE9",
        surface="#FAF8F5",
        surface_alt="#F4F0EB",
        surface_hover="#EBE5DE",
        border="#D6CEC5",
        border_strong="#BFB5AA",
        text_primary="#292622",
        text_secondary="#57514B",
        text_muted="#7B736B",
        accent="#526D9C",
        accent_hover="#425D8B",
        accent_pressed="#344B72",
        focus="#6582B3",
        input_bg="#FFFCF8",
        input_border="#CBC2B8",
        disabled_bg="#E9E3DC",
        disabled_text="#827A72",
        selection_bg="#DCE4F2",
        selection_text="#242424",
        button_bg="#FAF8F5",
        button_hover="#EBE5DE",
        button_pressed="#DDD5CC",
        primary_text="#FFFFFF",
        scrollbar_bg="#E7E0D8",
        scrollbar_handle="#B7ACA0",
        tooltip_bg="#292622",
        tooltip_text="#FAF8F5",
        **_LIGHT_SEMANTICS,
    ),
    "forest_teal": _tokens(
        app_bg="#10201F",
        surface="#172B2A",
        surface_alt="#1E3533",
        surface_hover="#29413F",
        border="#35504D",
        border_strong="#47635F",
        text_primary="#EDF5F3",
        text_secondary="#B7CAC6",
        text_muted="#839A95",
        accent="#46A6A0",
        accent_hover="#5BB8B1",
        accent_pressed="#328781",
        focus="#70C5BF",
        input_bg="#132523",
        input_border="#395752",
        disabled_bg="#1C302E",
        disabled_text="#7D928E",
        selection_bg="#235B57",
        selection_text="#F1FAF8",
        button_bg="#1E3533",
        button_hover="#29413F",
        button_pressed="#142927",
        primary_text="#062523",
        scrollbar_bg="#10201F",
        scrollbar_handle="#47635F",
        tooltip_bg="#EDF5F3",
        tooltip_text="#10201F",
        **_DARK_SEMANTICS,
    ),
}


def normalize_theme_id(theme: str) -> str:
    selected = (theme or "system").strip().lower()
    selected = THEME_ALIASES.get(selected, selected)
    return selected if selected in THEME_CHOICES else "system"


def resolve_theme(theme: str) -> str:
    selected = normalize_theme_id(theme)
    if selected == "system":
        # Qt platform theme detection is intentionally conservative here; the
        # safe fallback is the anti-glare light palette.
        return "soft_light"
    return selected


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
    stylesheet = """
    QWidget {
        background: __APP_BG__;
        color: __TEXT_PRIMARY__;
        font-family: "Segoe UI";
        font-size: __BODY_FONT__px;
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
        border-radius: 8px;
    }

    QLabel#appTitle, QLabel#pageTitle {
        color: __TEXT_PRIMARY__;
        font-size: __PAGE_FONT__px;
        font-weight: 800;
    }

    QLabel#appSubtitle, QLabel#pageSubtitle {
        color: __TEXT_MUTED__;
        font-size: __CAPTION_FONT__px;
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
        border-radius: 7px;
        min-width: 0;
    }

    QWidget#cardHeader, QToolButton#cardHeaderButton {
        background: __SURFACE_ALT__;
        color: __TEXT_PRIMARY__;
    }

    QWidget#cardHeader {
        min-height: __CARD_HEADER_HEIGHT__px;
        max-height: __CARD_HEADER_HEIGHT__px;
        border-radius: 7px;
    }

    QToolButton#cardHeaderButton {
        border: 0;
        border-radius: 7px;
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
        background: __SURFACE_ALT__;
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
        border-radius: 7px;
        color: __TEXT_PRIMARY__;
        min-height: 28px;
        padding: 5px 8px;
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
        border-top-left-radius: 7px;
        border-top-right-radius: 7px;
        color: __TEXT_SECONDARY__;
        min-width: 0;
        padding: 6px 8px;
    }

    QTabBar::tab:selected {
        background: __SURFACE__;
        color: __TEXT_PRIMARY__;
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
        spacing: 5px;
        color: __TEXT_PRIMARY__;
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
        width: 14px;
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
