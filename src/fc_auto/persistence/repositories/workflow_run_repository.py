from __future__ import annotations

from datetime import datetime, timezone
import sqlite3

from fc_auto.domain.enums import ActionType, StopReason


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class WorkflowRunRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def create_run(self, profile_id: int | None, action_type: ActionType) -> int:
        timestamp = _now()
        cursor = self.connection.execute(
            """
            INSERT INTO workflow_runs (
                profile_id, action_type, status, started_at, created_at, updated_at
            ) VALUES (?, ?, 'RUNNING', ?, ?, ?)
            """,
            (profile_id, action_type.value, timestamp, timestamp, timestamp),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def mark_success(self, workflow_run_id: int, stop_reason: StopReason, target_price: int | None = None) -> None:
        self._finish(workflow_run_id, "SUCCESS", stop_reason, target_price=target_price)

    def mark_failed(self, workflow_run_id: int, stop_reason: StopReason, error_message: str) -> None:
        self._finish(workflow_run_id, "FAILED", stop_reason, error_message=error_message)

    def mark_stopped(self, workflow_run_id: int, stop_reason: StopReason) -> None:
        self._finish(workflow_run_id, "STOPPED", stop_reason)

    def update_retry_count(self, workflow_run_id: int, retry_count: int) -> None:
        self.connection.execute(
            "UPDATE workflow_runs SET retry_count = ?, updated_at = ? WHERE id = ?",
            (retry_count, _now(), workflow_run_id),
        )
        self.connection.commit()

    def get_run(self, workflow_run_id: int) -> sqlite3.Row | None:
        return self.connection.execute("SELECT * FROM workflow_runs WHERE id = ?", (workflow_run_id,)).fetchone()

    def _finish(
        self,
        workflow_run_id: int,
        status: str,
        stop_reason: StopReason,
        target_price: int | None = None,
        error_message: str | None = None,
    ) -> None:
        timestamp = _now()
        self.connection.execute(
            """
            UPDATE workflow_runs
            SET status = ?, ended_at = ?, stop_reason = ?, target_price = COALESCE(?, target_price),
                error_message = ?, updated_at = ?
            WHERE id = ?
            """,
            (status, timestamp, stop_reason.value, target_price, error_message, timestamp, workflow_run_id),
        )
        self.connection.commit()
