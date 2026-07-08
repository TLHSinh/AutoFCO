from __future__ import annotations

from datetime import datetime, timezone
import sqlite3


class ErrorReportRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save_report(
        self,
        error_type: str,
        error_message: str,
        workflow_run_id: int | None = None,
        stack_trace: str | None = None,
        state: str | None = None,
        screenshot_path: str | None = None,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO error_reports (
                workflow_run_id, error_type, error_message, stack_trace, state,
                screenshot_path, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                workflow_run_id,
                error_type,
                error_message,
                stack_trace,
                state,
                screenshot_path,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        self.connection.commit()
        return int(cursor.lastrowid)
