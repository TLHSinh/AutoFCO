from __future__ import annotations

from datetime import datetime, timezone
import sqlite3


class AppSettingsRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def set_value(self, key: str, value: str | None, value_type: str = "string") -> None:
        self.connection.execute(
            """
            INSERT INTO app_settings(key, value, value_type, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                value_type = excluded.value_type,
                updated_at = excluded.updated_at
            """,
            (key, value, value_type, datetime.now(timezone.utc).isoformat()),
        )
        self.connection.commit()

    def get_value(self, key: str) -> str | None:
        row = self.connection.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row and row["value"] is not None else None
