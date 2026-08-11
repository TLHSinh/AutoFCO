from __future__ import annotations

from dataclasses import dataclass
from typing import Any

try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QFormLayout,
        QGroupBox,
        QGridLayout,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QTableWidget,
        QTableWidgetItem,
        QTextEdit,
        QVBoxLayout,
    )

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent.
    Qt = None
    QFormLayout = object  # type: ignore[assignment]
    QGroupBox = object  # type: ignore[assignment]
    QGridLayout = object  # type: ignore[assignment]
    QHBoxLayout = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QPushButton = object  # type: ignore[assignment]
    QTableWidget = object  # type: ignore[assignment]
    QTableWidgetItem = object  # type: ignore[assignment]
    QTextEdit = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


@dataclass(frozen=True, slots=True)
class CalibrationRegionRow:
    code: str
    group: str
    region_name: str
    display_name: str
    purpose: str
    usage: str
    status: str

    def to_row(self) -> list[str]:
        return [
            self.code,
            self.group,
            self.region_name,
            self.display_name,
            self.purpose,
            self.usage,
            self.status,
        ]


_REGION_ROWS: tuple[CalibrationRegionRow, ...] = (
    CalibrationRegionRow(
        "R01",
        "Favorite players page",
        "favorite_list",
        "favorite_list_area",
        "Favorite-player table body.",
        "window awareness, click guard",
        "configured",
    ),
    CalibrationRegionRow(
        "R02",
        "Favorite players page",
        "player_row_area",
        "player_row_1",
        "First row reference for configured player position.",
        "click target, click guard",
        "configured",
    ),
    CalibrationRegionRow(
        "R03",
        "Favorite players page",
        "player_row_2_reference",
        "player_row_2",
        "Second row reference used to validate row height.",
        "row layout reference",
        "configured",
    ),
    CalibrationRegionRow(
        "R04",
        "Favorite players page",
        "buy_button",
        "buy_button",
        "Opens the BUY window.",
        "click target",
        "configured",
    ),
    CalibrationRegionRow(
        "R05",
        "Favorite players page",
        "sell_button",
        "sell_button",
        "Opens the SELL window.",
        "click target",
        "configured",
    ),
    CalibrationRegionRow(
        "B01",
        "Buy player window",
        "buy_window",
        "buy_window",
        "Main BUY popup bounds.",
        "window detection, click guard",
        "configured",
    ),
    CalibrationRegionRow(
        "B02",
        "Buy player window",
        "max_price",
        "max_price_region",
        "Maximum price reading area.",
        "text reading",
        "configured",
    ),
    CalibrationRegionRow(
        "B03",
        "Buy player window",
        "price_input",
        "buy_price_input",
        "BUY price input field.",
        "click target, text reading",
        "configured",
    ),
    CalibrationRegionRow(
        "B04",
        "Buy player window",
        "quantity_input",
        "buy_quantity_input",
        "BUY quantity input field.",
        "click target, text reading",
        "configured",
    ),
    CalibrationRegionRow(
        "B05",
        "Buy player window",
        "buy_confirm_button",
        "buy_confirm_button",
        "Confirms BUY submission.",
        "click target",
        "configured",
    ),
    CalibrationRegionRow(
        "B06",
        "Buy player window",
        "cancel_button",
        "buy_cancel_button",
        "Cancels or closes the BUY popup.",
        "click target",
        "configured",
    ),
    CalibrationRegionRow(
        "B07",
        "Buy player window",
        "order_table",
        "buy_order_table",
        "BUY pending-order table.",
        "table verification",
        "configured",
    ),
    CalibrationRegionRow(
        "B08",
        "Buy player window",
        "buy_order_table_last_row",
        "buy_order_table_last_row",
        "Last valid BUY order row for success checks.",
        "table verification",
        "configured",
    ),
    CalibrationRegionRow(
        "S01",
        "Sell player window",
        "sell_window",
        "sell_window",
        "Main SELL popup bounds.",
        "window detection, click guard",
        "configured; recalibration recommended",
    ),
    CalibrationRegionRow(
        "S02",
        "Sell player window",
        "min_price",
        "min_price_region",
        "Minimum price reading area.",
        "text reading",
        "configured; recalibration recommended",
    ),
    CalibrationRegionRow(
        "S03",
        "Sell player window",
        "price_input",
        "sell_price_input",
        "SELL price input field.",
        "click target, text reading",
        "configured; recalibration recommended",
    ),
    CalibrationRegionRow(
        "S04",
        "Sell player window",
        "quantity_input",
        "sell_quantity_input",
        "SELL quantity input field.",
        "click target, text reading",
        "configured; recalibration recommended",
    ),
    CalibrationRegionRow(
        "S05",
        "Sell player window",
        "sell_confirm_button",
        "sell_confirm_button",
        "Confirms SELL submission.",
        "click target",
        "configured; recalibration recommended",
    ),
    CalibrationRegionRow(
        "S06",
        "Sell player window",
        "cancel_button",
        "sell_cancel_button",
        "Cancels or closes the SELL popup.",
        "click target",
        "configured; recalibration recommended",
    ),
    CalibrationRegionRow(
        "S07",
        "Sell player window",
        "order_table",
        "sell_order_table",
        "SELL pending-order table.",
        "table verification",
        "configured; recalibration recommended",
    ),
    CalibrationRegionRow(
        "S08",
        "Sell player window",
        "sell_order_table_first_row",
        "sell_order_table_first_row",
        "First SELL order row for success checks.",
        "table verification",
        "configured; recalibration recommended",
    ),
    CalibrationRegionRow(
        "P01",
        "Pending references",
        "success_popup",
        "success_popup",
        "Success popup reference is not annotated yet.",
        "pending verification",
        "pending",
    ),
    CalibrationRegionRow(
        "P02",
        "Pending references",
        "error_popup",
        "error_popup",
        "Error popup reference is not annotated yet.",
        "pending verification",
        "pending",
    ),
)


def default_calibration_rows() -> list[CalibrationRegionRow]:
    return list(_REGION_ROWS)


if PYSIDE_AVAILABLE:

    class CalibrationPanel(QGroupBox):  # type: ignore[misc]
        def __init__(self, rows: list[CalibrationRegionRow] | None = None) -> None:
            super().__init__("Mock Calibration Readiness")
            self._rows = list(rows) if rows is not None else default_calibration_rows()
            self._build_ui()
            self.refresh()

        def refresh(self) -> None:
            self.region_table.setRowCount(0)
            for row in self._rows:
                self._append_region_row(row)
            self.summary_area.setPlainText(self._summary_text())

        def region_codes(self) -> list[str]:
            return [row.code for row in self._rows]

        def region_names(self) -> list[str]:
            return [row.region_name for row in self._rows]

        def set_profile_details(
            self,
            *,
            profile_id: str,
            status: str,
            fixed_profile_path: str,
            digit_template_dir: str,
            threshold: str,
        ) -> None:
            self.profile_id_value.setText(profile_id)
            self.profile_status_value.setText(status)
            self.fixed_profile_value.setText(fixed_profile_path or "-")
            self.template_dir_value.setText(digit_template_dir or "-")
            self.threshold_value.setText(threshold)

        def set_registry_entries(self, entries: list[str]) -> None:
            self.registry_entries_area.setPlainText("\n".join(entries))

        def _build_ui(self) -> None:
            root_layout = QVBoxLayout(self)

            self.mode_label = QLabel("MOCK / DRY-RUN CALIBRATION")
            self.mode_label.setObjectName("calibrationModeLabel")
            self.mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            root_layout.addWidget(self.mode_label)

            profile_form = QFormLayout()
            self.profile_id_value = QLabel("unknown")
            self.profile_status_value = QLabel("unknown")
            self.fixed_profile_value = QLabel("-")
            self.template_dir_value = QLabel("-")
            self.threshold_value = QLabel("default")
            for value in (
                self.profile_id_value,
                self.profile_status_value,
                self.fixed_profile_value,
                self.template_dir_value,
                self.threshold_value,
            ):
                value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                value.setWordWrap(True)
            profile_form.addRow("Selected profile", self.profile_id_value)
            profile_form.addRow("Status", self.profile_status_value)
            profile_form.addRow("Fixed profile", self.fixed_profile_value)
            profile_form.addRow("Digit templates", self.template_dir_value)
            profile_form.addRow("buy.max_price threshold", self.threshold_value)
            root_layout.addLayout(profile_form)

            root_layout.addWidget(QLabel("Profile registry entries"))
            self.registry_entries_area = QTextEdit()
            self.registry_entries_area.setReadOnly(True)
            self.registry_entries_area.setMinimumHeight(70)
            root_layout.addWidget(self.registry_entries_area)

            capture_buttons = QGridLayout()
            self.capture_favorite_button = QPushButton("Capture Favorite Page")
            self.capture_buy_button = QPushButton("Capture BUY Modal")
            self.open_capture_folder_button = QPushButton("Open Latest Capture Folder")
            capture_buttons.addWidget(self.capture_favorite_button, 0, 0)
            capture_buttons.addWidget(self.capture_buy_button, 0, 1)
            capture_buttons.addWidget(self.open_capture_folder_button, 1, 0, 1, 2)
            root_layout.addLayout(capture_buttons)

            self.region_table = QTableWidget(0, 7)
            self.region_table.setHorizontalHeaderLabels(
                ["Code", "Group", "Region", "Display name", "Purpose", "Usage", "Status"]
            )
            self.region_table.setMinimumHeight(240)
            self.region_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            root_layout.addWidget(self.region_table)

            self.summary_area = QTextEdit()
            self.summary_area.setReadOnly(True)
            self.summary_area.setMinimumHeight(80)
            root_layout.addWidget(self.summary_area)

            self.refresh_button = QPushButton("Refresh Readiness")
            root_layout.addWidget(self.refresh_button)
            self.refresh_button.clicked.connect(self.refresh)

        def _append_region_row(self, row: CalibrationRegionRow) -> None:
            row_index = self.region_table.rowCount()
            self.region_table.insertRow(row_index)
            for column_index, value in enumerate(row.to_row()):
                self.region_table.setItem(row_index, column_index, QTableWidgetItem(value))

        def _summary_text(self) -> str:
            configured_count = sum(1 for row in self._rows if row.status.startswith("configured"))
            pending_count = sum(1 for row in self._rows if row.status == "pending")
            return (
                "Fixed-profile calibration reference.\n"
                f"Configured reference rows: {configured_count}\n"
                f"Pending reference rows: {pending_count}\n"
                "Capture buttons run the no-click diagnostic script only; no region files are modified."
            )

else:

    class CalibrationPanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create CalibrationPanel.") from _PYSIDE_IMPORT_ERROR
