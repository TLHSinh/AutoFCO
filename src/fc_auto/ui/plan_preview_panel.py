from __future__ import annotations

from typing import Any

from fc_auto.safety.action_plan_builder import SemanticActionPlan

try:  # pragma: no cover - exercised in environments with PySide6 installed.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QGroupBox,
        QLabel,
        QPushButton,
        QTableWidget,
        QTableWidgetItem,
        QVBoxLayout,
    )

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent.
    Qt = None
    QGroupBox = object  # type: ignore[assignment]
    QLabel = object  # type: ignore[assignment]
    QPushButton = object  # type: ignore[assignment]
    QTableWidget = object  # type: ignore[assignment]
    QTableWidgetItem = object  # type: ignore[assignment]
    QVBoxLayout = object  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


if PYSIDE_AVAILABLE:

    class PlanPreviewPanel(QGroupBox):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__("Dry-Run Plan Preview")
            self.latest_plan: SemanticActionPlan | None = None
            self._build_ui()
            self.clear_preview()

        def display_plan(self, plan: SemanticActionPlan) -> None:
            self.latest_plan = plan
            self.summary_label.setText(
                "Workflow: {workflow} | Favorite row: {row} | Reset: {reset} | Steps: {count}".format(
                    workflow=plan.workflow_type,
                    row=plan.favorite_row,
                    reset=plan.reset_window_expression or "-",
                    count=len(plan.steps),
                )
            )
            self.error_label.clear()
            self.step_table.setRowCount(0)
            for step in plan.steps:
                self._append_step(step.to_dict())

        def display_error(self, message: str) -> None:
            self.latest_plan = None
            self.summary_label.setText("Plan preview failed.")
            self.error_label.setText(message)
            self.step_table.setRowCount(0)

        def clear_preview(self) -> None:
            self.latest_plan = None
            self.summary_label.setText("No dry-run plan preview has been generated.")
            self.error_label.clear()
            self.step_table.setRowCount(0)

        def _build_ui(self) -> None:
            root_layout = QVBoxLayout(self)

            self.mode_label = QLabel("MOCK / DRY-RUN PLAN PREVIEW")
            self.mode_label.setObjectName("planPreviewModeLabel")
            self.mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            root_layout.addWidget(self.mode_label)

            self.preview_button = QPushButton("Preview Plan")
            root_layout.addWidget(self.preview_button)

            self.summary_label = QLabel()
            self.summary_label.setWordWrap(True)
            root_layout.addWidget(self.summary_label)

            self.error_label = QLabel()
            self.error_label.setWordWrap(True)
            root_layout.addWidget(self.error_label)

            self.step_table = QTableWidget(0, 6)
            self.step_table.setHorizontalHeaderLabels(
                ["#", "Semantic action", "Region", "Action type", "Click point", "Purpose"]
            )
            self.step_table.setMinimumHeight(420)
            self.step_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            root_layout.addWidget(self.step_table)

        def _append_step(self, step: dict[str, Any]) -> None:
            request = step["request"]
            click_point = request.get("click_point")
            click_text = "-"
            if click_point:
                click_text = f"{click_point['x']}, {click_point['y']}"
            values = [
                str(step["index"]),
                str(step["semantic_action"]),
                str(request["region_id"]),
                str(request["action_type"]),
                click_text,
                str(step["purpose"]),
            ]

            row_index = self.step_table.rowCount()
            self.step_table.insertRow(row_index)
            for column_index, value in enumerate(values):
                self.step_table.setItem(row_index, column_index, QTableWidgetItem(value))

else:

    class PlanPreviewPanel:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("PySide6 is required to create PlanPreviewPanel.") from _PYSIDE_IMPORT_ERROR
