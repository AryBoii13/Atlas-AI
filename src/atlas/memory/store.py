"""SQLite memory store for Atlas: episodes, habits, preferences, and training feedback."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryStore:
    """Persistent local SQLite store for Atlas's episodic memory and habit learning."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS episodes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    user_input TEXT NOT NULL,
                    screen_app TEXT DEFAULT '',
                    screen_title TEXT DEFAULT '',
                    screen_summary TEXT DEFAULT '',
                    assistant_reply TEXT NOT NULL,
                    tool_calls_json TEXT DEFAULT '[]',
                    outcome TEXT DEFAULT 'ok',
                    rating INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS activity_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    hour_local INTEGER NOT NULL,
                    weekday_local INTEGER NOT NULL,
                    app_name TEXT NOT NULL,
                    window_title TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    detail TEXT DEFAULT ''
                );

                CREATE INDEX IF NOT EXISTS idx_activity_app_hour
                    ON activity_events (app_name, hour_local);
                """
            )

    def log_episode(
        self,
        *,
        user_input: str,
        assistant_reply: str,
        screen_app: str = "",
        screen_title: str = "",
        screen_summary: str = "",
        tool_calls: list[dict[str, Any]] | None = None,
        outcome: str = "ok",
        rating: int = 0,
    ) -> int:
        """Persist a full interaction episode for memory and future fine-tuning."""
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO episodes (
                    created_at, user_input, screen_app, screen_title,
                    screen_summary, assistant_reply, tool_calls_json, outcome, rating
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _utc_now(),
                    user_input,
                    screen_app,
                    screen_title,
                    screen_summary,
                    assistant_reply,
                    json.dumps(tool_calls or [], ensure_ascii=False),
                    outcome,
                    rating,
                ),
            )
            return int(cur.lastrowid)

    def rate_last_episode(self, rating: int, corrected_reply: str | None = None) -> bool:
        """Store user feedback (+1 good, -1 bad) and optional ideal reply on the latest episode."""
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM episodes ORDER BY id DESC LIMIT 1").fetchone()
            if not row:
                return False
            if corrected_reply is not None:
                conn.execute(
                    "UPDATE episodes SET rating = ?, assistant_reply = ? WHERE id = ?",
                    (rating, corrected_reply, row["id"]),
                )
            else:
                conn.execute("UPDATE episodes SET rating = ? WHERE id = ?", (rating, row["id"]))
            return True

    def recent_episodes(self, limit: int = 6) -> list[dict[str, Any]]:
        """Fetch most recent interaction episodes in chronological order."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM episodes ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in reversed(rows)]

    def set_preference(self, key: str, value: str) -> None:
        """Upsert a learned user preference or fact."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO preferences (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key.strip(), value.strip(), _utc_now()),
            )

    def get_preferences(self) -> dict[str, str]:
        """Return all stored user preferences."""
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM preferences ORDER BY key").fetchall()
        return {r["key"]: r["value"] for r in rows}

    def log_activity(
        self,
        *,
        app_name: str,
        window_title: str,
        action_type: str,
        detail: str = "",
    ) -> None:
        """Record a user or Atlas desktop activity event for habit discovery."""
        now_local = datetime.now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO activity_events (
                    created_at, hour_local, weekday_local, app_name,
                    window_title, action_type, detail
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _utc_now(),
                    now_local.hour,
                    now_local.weekday(),
                    app_name,
                    window_title,
                    action_type,
                    detail,
                ),
            )

    def top_habits(self, limit: int = 8) -> list[dict[str, Any]]:
        """Summarize recurring app/action habits by local hour."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT app_name, action_type, hour_local, COUNT(*) AS hits
                FROM activity_events
                GROUP BY app_name, action_type, hour_local
                HAVING hits >= 2
                ORDER BY hits DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
