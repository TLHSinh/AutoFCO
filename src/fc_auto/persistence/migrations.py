from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sqlite3


class MigrationRunner:
    def __init__(self, migrations_dir: Path | str | None = None) -> None:
        self.migrations_dir = Path(migrations_dir) if migrations_dir else Path(__file__).with_name("migrations_sql")

    def apply(self, connection: sqlite3.Connection) -> list[str]:
        self._ensure_migration_table(connection)
        applied = self._applied_versions(connection)
        applied_now: list[str] = []
        for migration_path in sorted(self.migrations_dir.glob("*.sql")):
            version = migration_path.stem
            if version in applied:
                continue
            connection.executescript(migration_path.read_text(encoding="utf-8"))
            connection.execute(
                "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                (version, datetime.now(timezone.utc).isoformat()),
            )
            applied_now.append(version)
        connection.commit()
        return applied_now

    def _ensure_migration_table(self, connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                version TEXT NOT NULL UNIQUE,
                applied_at TEXT NOT NULL
            )
            """
        )
        connection.commit()

    def _applied_versions(self, connection: sqlite3.Connection) -> set[str]:
        rows = connection.execute("SELECT version FROM schema_migrations").fetchall()
        return {str(row["version"]) for row in rows}
