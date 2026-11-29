"""Progress events for async operator runs."""
from __future__ import annotations

import json
import sqlite3
import time


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_operator_events ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, event TEXT, "
        "payload_json TEXT, created_at INTEGER)"
    )
    conn.commit()


def add(conn: sqlite3.Connection, session_id: int, event: str, payload: dict | None = None) -> None:
    ensure_schema(conn)
    conn.execute("INSERT INTO agi_operator_events(session_id,event,payload_json,created_at) "
                 "VALUES(?,?,?,?)",
                 (session_id, event, json.dumps(payload or {}, ensure_ascii=False), int(time.time())))
    conn.commit()


def list_for(conn: sqlite3.Connection, session_id: int, limit: int = 50) -> list[dict]:
    ensure_schema(conn)
    rows = conn.execute(
        "SELECT id,event,payload_json,created_at FROM agi_operator_events "
        "WHERE session_id=? ORDER BY id DESC LIMIT ?", (session_id, limit)).fetchall()
    keys = ("id", "event", "payload_json", "created_at")
    return [dict(zip(keys, row)) for row in reversed(rows)]
