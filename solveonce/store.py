"""Local application state (separate from the context backend)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import default_db_path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


SCHEMA = """
CREATE TABLE IF NOT EXISTS app_kv (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ticket_runs (
    ticket_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    run_json TEXT NOT NULL
);
"""


class AppStore:
    def __init__(self, db_path: str | Path | None = None):
        self.db_path = Path(db_path) if db_path else default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def get_kv(self, key: str, default: Any = None) -> Any:
        with self._conn() as conn:
            row = conn.execute("SELECT value FROM app_kv WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except json.JSONDecodeError:
            return row["value"]

    def set_kv(self, key: str, value: Any) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO app_kv(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)),
            )

    def save_run(self, run: dict[str, Any]) -> None:
        now = _now()
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO ticket_runs(ticket_id, status, updated_at, run_json) VALUES(?,?,?,?) "
                "ON CONFLICT(ticket_id) DO UPDATE SET status=excluded.status, updated_at=excluded.updated_at, run_json=excluded.run_json",
                (run["ticket_id"], run.get("status", "solved"), now, json.dumps(run)),
            )

    def get_run(self, ticket_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT run_json FROM ticket_runs WHERE ticket_id=?", (ticket_id,)).fetchone()
        return json.loads(row["run_json"]) if row else None

    def list_runs(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT run_json FROM ticket_runs ORDER BY updated_at DESC").fetchall()
        return [json.loads(r["run_json"]) for r in rows]

    def runs_by_ticket(self) -> dict[str, dict[str, Any]]:
        return {r["ticket_id"]: r for r in self.list_runs()}

    def reset_runs(self) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM ticket_runs")
