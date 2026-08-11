from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


PREFLIGHT_PASS = "PASS"
PREFLIGHT_WARN = "WARN"
PREFLIGHT_BLOCKED = "BLOCKED"


_REASON_MESSAGES: dict[str, dict[str, str]] = {
    "ADMIN_REQUIRED_NOT_ELEVATED": {
        "en": "Execute BUY is blocked because the UI is not running as Administrator.",
        "vi": "Chay mua that bi chan vi UI chua co quyen Administrator.",
    },
    "GEOMETRY_NOT_INSPECTED": {
        "en": "Execute BUY is blocked because geometry has not been inspected in this UI session.",
        "vi": "Chay mua that bi chan vi chua kiem tra profile/kich thuoc game trong phien UI nay.",
    },
    "PROFILE_STATUS_UNKNOWN": {
        "en": "Execute BUY is blocked because the selected profile status is unknown.",
        "vi": "Chay mua that bi chan vi UI chua biet trang thai profile.",
    },
    "PROFILE_NOT_VALIDATED": {
        "en": "Execute BUY is blocked because the selected profile is not validated.",
        "vi": "Chay mua that bi chan vi profile chua validated.",
    },
    "PROFILE_MATCH_TOLERANCE": {
        "en": "Selected profile uses a registered size tolerance; canonical coordinates are not runtime-scaled.",
        "vi": "Profile duoc chon bang dung sai kich thuoc; toa do chuan khong bi scale runtime.",
    },
    "RESET_WINDOW_INVALID": {
        "en": "Execute BUY is blocked because the reset window is invalid.",
        "vi": "Chay mua that bi chan vi gio reset khong hop le.",
    },
    "FAVORITE_ROW_INVALID": {
        "en": "Execute BUY is blocked because the favorite row is invalid.",
        "vi": "Chay mua that bi chan vi dong cau thu khong hop le.",
    },
    "EXECUTE_ACK_NOT_CHECKED": {
        "en": "Execute BUY is blocked because execute acknowledgement is not checked.",
        "vi": "Chay mua that bi chan vi chua tick xac nhan co the dat mot lenh mua that.",
    },
    "SUBMIT_FAST_ACK_NOT_CHECKED": {
        "en": "Execute BUY is blocked because submit-fast risk acknowledgement is not checked.",
        "vi": "Chay mua that bi chan vi chua tick xac nhan rui ro submit-fast.",
    },
    "TOKENS_MISSING_OR_INVALID": {
        "en": "Execute BUY is blocked because the static submit token policy is missing or invalid.",
        "vi": "Chay mua that bi chan vi cau hinh token submit tinh bi thieu hoac khong hop le.",
    },
    "PROCESS_ALREADY_RUNNING": {
        "en": "Execute BUY is blocked because another process is already running.",
        "vi": "Chay mua that bi chan vi dang co process khac chay.",
    },
    "CURRENT_TIME_OUTSIDE_RESET_WINDOW_WARNING": {
        "en": "Current time is outside the reset window; the CLI may wait or stop safely.",
        "vi": "Thoi gian hien tai nam ngoai cua so reset; CLI co the cho hoac dung an toan.",
    },
    "FOCUS_GAME_FAILED": {
        "en": "Execute BUY is blocked because FC Online focus preparation failed.",
        "vi": "Chay mua that bi chan vi khong the dua FC Online len truoc.",
    },
    "GAME_FOCUS_PREPARATION_DISABLED": {
        "en": "Game focus preparation is disabled; the CLI foreground handoff still applies.",
        "vi": "Chuan bi focus game dang tat; CLI van se doi foreground an toan.",
    },
    "COMMAND_BUILD_FAILED": {
        "en": "Execute BUY is blocked because the command could not be built.",
        "vi": "Chay mua that bi chan vi khong tao duoc lenh chay.",
    },
}


_CHECK_LABELS: dict[str, dict[str, str]] = {
    "admin": {"en": "Admin privileges", "vi": "Quyen Admin"},
    "geometry": {"en": "Geometry inspected", "vi": "Da kiem tra profile"},
    "profile": {"en": "Profile validated", "vi": "Profile validated"},
    "favorite_row": {"en": "Favorite row valid", "vi": "Dong cau thu hop le"},
    "reset_window": {"en": "Reset window valid", "vi": "Gio reset hop le"},
    "tokens": {"en": "Submit tokens valid", "vi": "Token submit hop le"},
    "execute_ack": {
        "en": "Execute acknowledgement",
        "vi": "Xac nhan co the dat mot lenh mua that",
    },
    "submit_fast_ack": {
        "en": "Submit-fast acknowledgement",
        "vi": "Xac nhan rui ro submit-fast",
    },
    "game_focus": {"en": "Game focus preparation", "vi": "Chuan bi focus FC Online"},
}


@dataclass(frozen=True, slots=True)
class ExecutePreflightCheck:
    check_name: str
    result: str
    reason_code: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "check_name": self.check_name,
            "result": self.result,
            "reason_code": self.reason_code,
            "message": self.message,
        }


@dataclass(frozen=True, slots=True)
class ExecutePreflightResult:
    checks: tuple[ExecutePreflightCheck, ...]

    @property
    def blocked_checks(self) -> tuple[ExecutePreflightCheck, ...]:
        return tuple(check for check in self.checks if check.result == PREFLIGHT_BLOCKED)

    @property
    def warning_checks(self) -> tuple[ExecutePreflightCheck, ...]:
        return tuple(check for check in self.checks if check.result == PREFLIGHT_WARN)

    @property
    def can_continue(self) -> bool:
        return not self.blocked_checks

    @property
    def primary_block_reason(self) -> str:
        if self.blocked_checks:
            return self.blocked_checks[0].reason_code
        if self.warning_checks:
            return self.warning_checks[0].reason_code
        return "PASS"

    def to_dict(self) -> dict[str, Any]:
        return {
            "can_continue": self.can_continue,
            "blocked": [check.to_dict() for check in self.blocked_checks],
            "warnings": [check.to_dict() for check in self.warning_checks],
            "checks": [check.to_dict() for check in self.checks],
        }


def localized_reason(reason_code: str, language: str) -> str:
    messages = _REASON_MESSAGES.get(reason_code, {})
    return messages.get(language, messages.get("en", reason_code))


def localized_check_label(check_name: str, language: str) -> str:
    labels = _CHECK_LABELS.get(check_name, {})
    return labels.get(language, labels.get("en", check_name))


def make_preflight_check(
    check_name: str,
    result: str,
    reason_code: str,
    language: str,
    *,
    message: str | None = None,
) -> ExecutePreflightCheck:
    return ExecutePreflightCheck(
        check_name=localized_check_label(check_name, language),
        result=result,
        reason_code=reason_code,
        message=message or localized_reason(reason_code, language),
    )


def hhmmss_seconds(value: str) -> int:
    hours, minutes, seconds = (int(part) for part in value.split(":"))
    return hours * 3600 + minutes * 60 + seconds


def is_inside_reset_window(start: str, end: str, now: datetime | None = None) -> bool:
    current_time = (now or datetime.now().astimezone()).time()
    current = current_time.hour * 3600 + current_time.minute * 60 + current_time.second
    start_seconds = hhmmss_seconds(start)
    end_seconds = hhmmss_seconds(end)
    if start_seconds == end_seconds:
        return False
    if start_seconds < end_seconds:
        return start_seconds <= current < end_seconds
    return current >= start_seconds or current < end_seconds


try:  # pragma: no cover - exercised only when PySide6 is available.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QDialog,
        QDialogButtonBox,
        QLabel,
        QTableWidget,
        QTableWidgetItem,
        QVBoxLayout,
    )

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    Qt = None
    QDialog = object  # type: ignore[assignment]
    QDialogButtonBox = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QTableWidget = object  # type: ignore[assignment]
    QTableWidgetItem = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


if PYSIDE_AVAILABLE:

    class ExecutePreflightDialog(QDialog):  # type: ignore[misc]
        def __init__(
            self,
            result: ExecutePreflightResult,
            *,
            language: str = "vi",
            parent: Any | None = None,
        ) -> None:
            super().__init__(parent)
            self.result = result
            self.setWindowTitle(
                "Kiem tra truoc khi chay mua that"
                if language == "vi"
                else "Execute BUY Preflight"
            )
            layout = QVBoxLayout(self)
            summary = QLabel(
                "Co muc bi chan. Hay sua cac muc BLOCKED truoc khi tiep tuc."
                if result.blocked_checks and language == "vi"
                else (
                    "Blocked items must be fixed before continuing."
                    if result.blocked_checks
                    else (
                        "Chi co canh bao. Ban co the tiep tuc neu da xac nhan."
                        if language == "vi"
                        else "Warnings only. You may continue after reviewing them."
                    )
                )
            )
            summary.setWordWrap(True)
            layout.addWidget(summary)
            self.table = QTableWidget(len(result.checks), 3)
            self.table.setHorizontalHeaderLabels(("Check", "Result", "Reason"))
            self.table.verticalHeader().setVisible(False)
            for row, check in enumerate(result.checks):
                for column, value in enumerate((check.check_name, check.result, check.message)):
                    item = QTableWidgetItem(value)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.table.setItem(row, column, item)
            self.table.resizeColumnsToContents()
            layout.addWidget(self.table)
            self.buttons = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
            )
            continue_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
            continue_button.setText(
                "Tiep tuc" if language == "vi" else "Continue"
            )
            continue_button.setEnabled(result.can_continue)
            self.buttons.rejected.connect(self.reject)
            self.buttons.accepted.connect(self.accept)
            layout.addWidget(self.buttons)

else:

    class ExecutePreflightDialog:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError(
                "PySide6 is required to create ExecutePreflightDialog."
            ) from _PYSIDE_IMPORT_ERROR
