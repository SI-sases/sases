"""Prioritized next action for the DSH dispatcher."""
from __future__ import annotations

import sqlite3
import time

from . import backlog


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_dispatch_ledger ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER, agent_id TEXT, "
        "status TEXT NOT NULL, created_at INTEGER NOT NULL)"
    )
    conn.commit()


def _recent(conn: sqlite3.Connection, task_id: int, cooldown: int = 1800) -> bool:
    row = conn.execute(
        "SELECT 1 FROM agi_dispatch_ledger WHERE task_id=? AND created_at>? LIMIT 1",
        (int(task_id), int(time.time()) - cooldown)).fetchone()
    return bool(row)


def next_task(conn: sqlite3.Connection, node_id: str = "") -> dict:
    ensure_schema(conn)
    for task in backlog.list_ready(conn, 100):
        if node_id and str(task.get("node_id") or "local") != node_id:
            continue
        if int(task.get("requires_account") or 0):
            continue
        if int(task.get("requires_approval") or 0):
            continue
        if int(task.get("risk") or 0) >= 3:
            continue
        if _recent(conn, int(task["id"])):
            continue
        return {"kind": "task", "id": int(task["id"]), "goal": task.get("goal") or "",
                "score": backlog.score(task), "risk": task.get("risk") or 0,
                "requires_approval": bool(task.get("requires_approval")),
                "requires_account": bool(task.get("requires_account"))}
    return {"kind": "idle"}


def mark(conn: sqlite3.Connection, task_id: int, agent_id: str, status: str) -> None:
    ensure_schema(conn)
    conn.execute("INSERT INTO agi_dispatch_ledger(task_id,agent_id,status,created_at) "
                 "VALUES(?,?,?,?)", (int(task_id), agent_id, status, int(time.time())))
    conn.commit()
