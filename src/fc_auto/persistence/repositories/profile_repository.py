from __future__ import annotations

from datetime import datetime, timezone
import sqlite3
from typing import Any

from fc_auto.domain.enums import ActionType, SpeedMode
from fc_auto.domain.models import PlayerProfile


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProfileRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def create_profile(self, profile: PlayerProfile) -> int:
        timestamp = _now()
        cursor = self.connection.execute(
            """
            INSERT INTO profiles (
                name, position, action_type, quantity, reset_start, reset_end,
                retry_interval_ms, max_retry, stop_when_success, speed_mode,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                profile.name,
                profile.position,
                profile.action_type.value,
                profile.quantity,
                profile.reset_start,
                profile.reset_end,
                profile.retry_interval_ms,
                profile.max_retry,
                int(profile.stop_when_success),
                profile.speed_mode.value,
                timestamp,
                timestamp,
            ),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def get_profile(self, profile_id: int) -> PlayerProfile | None:
        row = self.connection.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return self._row_to_profile(row) if row else None

    def list_profiles(self) -> list[PlayerProfile]:
        rows = self.connection.execute("SELECT * FROM profiles ORDER BY id").fetchall()
        return [self._row_to_profile(row) for row in rows]

    def update_profile(self, profile_id: int, updates: dict[str, Any]) -> None:
        allowed = {
            "name",
            "position",
            "action_type",
            "quantity",
            "reset_start",
            "reset_end",
            "retry_interval_ms",
            "max_retry",
            "stop_when_success",
            "speed_mode",
            "is_active",
        }
        fields = {key: value for key, value in updates.items() if key in allowed}
        if not fields:
            return
        fields["updated_at"] = _now()
        assignments = ", ".join(f"{key} = ?" for key in fields)
        self.connection.execute(
            f"UPDATE profiles SET {assignments} WHERE id = ?",
            (*fields.values(), profile_id),
        )
        self.connection.commit()

    def delete_profile(self, profile_id: int) -> None:
        self.connection.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
        self.connection.commit()

    def _row_to_profile(self, row: sqlite3.Row) -> PlayerProfile:
        return PlayerProfile(
            profile_id=int(row["id"]),
            name=str(row["name"]),
            position=int(row["position"]),
            action_type=ActionType(str(row["action_type"])),
            quantity=int(row["quantity"]),
            reset_start=str(row["reset_start"]),
            reset_end=str(row["reset_end"]),
            retry_interval_ms=int(row["retry_interval_ms"]),
            max_retry=int(row["max_retry"]),
            stop_when_success=bool(row["stop_when_success"]),
            speed_mode=SpeedMode(str(row["speed_mode"])),
        )
