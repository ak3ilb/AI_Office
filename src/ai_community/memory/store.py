"""SQLite-backed store for tasks, state checkpoints, and the audit trail.

Uses the stdlib ``sqlite3`` module (no external async driver needed). The store
is the single source of truth for "what actually happened" — every file/shell
operation is written here so ``ai-office audit`` can show a faithful history.
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


@dataclass
class AuditEntry:
    id: int
    timestamp: float
    task_id: str
    agent: str
    operation: str
    path: str
    detail: str
    approved: bool

    @property
    def when(self) -> str:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.timestamp))


_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id          TEXT PRIMARY KEY,
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL,
    description TEXT NOT NULL,
    mode        TEXT NOT NULL,
    status      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS task_state (
    task_id   TEXT PRIMARY KEY,
    state_json TEXT NOT NULL,
    updated_at REAL NOT NULL,
    FOREIGN KEY (task_id) REFERENCES tasks(id)
);

CREATE TABLE IF NOT EXISTS tool_audit (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp REAL NOT NULL,
    task_id   TEXT NOT NULL,
    agent     TEXT NOT NULL,
    operation TEXT NOT NULL,
    path      TEXT NOT NULL,
    detail    TEXT NOT NULL,
    approved  INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_audit_task ON tool_audit(task_id);
"""


class MemoryStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    # -- tasks -------------------------------------------------------------
    def create_task(self, description: str, mode: str) -> str:
        task_id = uuid.uuid4().hex[:12]
        now = time.time()
        self._conn.execute(
            "INSERT INTO tasks (id, created_at, updated_at, description, mode, status)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (task_id, now, now, description, mode, "created"),
        )
        self._conn.commit()
        return task_id

    def update_task_status(self, task_id: str, status: str) -> None:
        self._conn.execute(
            "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
            (status, time.time(), task_id),
        )
        self._conn.commit()

    def get_task(self, task_id: str) -> Optional[sqlite3.Row]:
        cur = self._conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
        return cur.fetchone()

    def list_tasks(self, limit: int = 20) -> List[sqlite3.Row]:
        cur = self._conn.execute(
            "SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        return list(cur.fetchall())

    def latest_task_id(self) -> Optional[str]:
        cur = self._conn.execute("SELECT id FROM tasks ORDER BY created_at DESC LIMIT 1")
        row = cur.fetchone()
        return row["id"] if row else None

    # -- state checkpoint --------------------------------------------------
    def save_state(self, task_id: str, state_json: str) -> None:
        self._conn.execute(
            "INSERT INTO task_state (task_id, state_json, updated_at) VALUES (?, ?, ?)"
            " ON CONFLICT(task_id) DO UPDATE SET state_json = excluded.state_json,"
            " updated_at = excluded.updated_at",
            (task_id, state_json, time.time()),
        )
        self._conn.commit()

    def load_state(self, task_id: str) -> Optional[dict]:
        cur = self._conn.execute(
            "SELECT state_json FROM task_state WHERE task_id = ?", (task_id,)
        )
        row = cur.fetchone()
        return json.loads(row["state_json"]) if row else None

    # -- audit -------------------------------------------------------------
    def log_audit(
        self,
        task_id: str,
        agent: str,
        operation: str,
        path: str = "",
        detail: str = "",
        approved: bool = False,
    ) -> None:
        self._conn.execute(
            "INSERT INTO tool_audit (timestamp, task_id, agent, operation, path, detail, approved)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (time.time(), task_id, agent, operation, path, detail, 1 if approved else 0),
        )
        self._conn.commit()

    def get_audit(self, task_id: str) -> List[AuditEntry]:
        cur = self._conn.execute(
            "SELECT * FROM tool_audit WHERE task_id = ? ORDER BY id ASC", (task_id,)
        )
        return [
            AuditEntry(
                id=r["id"],
                timestamp=r["timestamp"],
                task_id=r["task_id"],
                agent=r["agent"],
                operation=r["operation"],
                path=r["path"],
                detail=r["detail"],
                approved=bool(r["approved"]),
            )
            for r in cur.fetchall()
        ]

    def close(self) -> None:
        self._conn.close()
