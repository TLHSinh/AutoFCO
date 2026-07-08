from __future__ import annotations

from datetime import datetime, timezone
import sqlite3


class OcrResultRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save_result(
        self,
        region_name: str,
        raw_text: str | None,
        normalized_text: str | None,
        numeric_value: int | None,
        confidence: float | None,
        engine_name: str | None,
        workflow_run_id: int | None = None,
        screenshot_path: str | None = None,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO ocr_results (
                workflow_run_id, region_name, raw_text, normalized_text, numeric_value,
                confidence, engine_name, screenshot_path, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                workflow_run_id,
                region_name,
                raw_text,
                normalized_text,
                numeric_value,
                confidence,
                engine_name,
                screenshot_path,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def list_results_by_run(self, workflow_run_id: int) -> list[sqlite3.Row]:
        return self.connection.execute(
            "SELECT * FROM ocr_results WHERE workflow_run_id = ? ORDER BY id",
            (workflow_run_id,),
        ).fetchall()
