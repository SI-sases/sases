"""Append-only retry ledger for incidents."""
from __future__ import annotations

import sqlite3
import time


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_retry_ledger ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id INTEGER NOT NULL, "
        "correlation_id TEXT, level TEXT NOT NULL, action TEXT NOT NULL, "
        "attempt INTEGER NOT NULL, result TEXT, error TEXT, created_at INTEGER NOT NULL)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_retry_incident ON agi_retry_ledger(incident_id)")
    conn.commit()


def record(conn: sqlite3.Connection, incident_id: int, level: str, action: str,
           attempt: int, result: str = "", error: str = "",
           correlation_id: str = "") -> int:
    ensure_schema(conn)
    cur = conn.execute(
        "INSERT INTO agi_retry_ledger(incident_id,correlation_id,level,action,attempt,result,error,created_at) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (int(incident_id), correlation_id, level, action, int(attempt), result, error,
         int(time.time())))
    conn.commit()
    return int(cur.lastrowid)


def list_for(conn: sqlite3.Connection, incident_id: int) -> list[dict]:
    ensure_schema(conn)
    rows = conn.execute(
        "SELECT incident_id,correlation_id,level,action,attempt,result,error,created_at "
        "FROM agi_retry_ledger WHERE incident_id=? ORDER BY id", (int(incident_id),)).fetchall()
    keys = ("incident_id", "correlation_id", "level", "action", "attempt",
            "result", "error", "created_at")
    return [dict(zip(keys, row)) for row in rows]
