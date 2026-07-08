from __future__ import annotations

from datetime import datetime, timezone
import json
import sqlite3
from typing import Any

from fc_auto.domain.enums import LogLevel, WorkflowState


class WorkflowEventRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def append_event(
        self,
        workflow_run_id: int,
        event_type: str,
        level: LogLevel,
        message: str,
        state: WorkflowState | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO workflow_events (
                workflow_run_id, event_type, state, level, message, metadata_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                workflow_run_id,
                event_type,
                state.value if state else None,
                level.value,
                message,
                json.dumps(metadata or {}, sort_keys=True),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def list_events_by_run(self, workflow_run_id: int) -> list[sqlite3.Row]:
        return self.connection.execute(
            "SELECT * FROM workflow_events WHERE workflow_run_id = ? ORDER BY id",
            (workflow_run_id,),
        ).fetchall()
