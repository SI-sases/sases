"""Allowlisted commands for enrolled clients."""
from __future__ import annotations

import json
import sqlite3
import time

ACTIONS = {"status", "report", "restart_client", "update_client"}


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_client_commands ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, client_id TEXT NOT NULL, action TEXT NOT NULL, "
        "payload_json TEXT, status TEXT NOT NULL DEFAULT 'pending', result_json TEXT, "
        "created_at INTEGER NOT NULL, claimed_at INTEGER, finished_at INTEGER)"
    )
    conn.commit()


def create(conn: sqlite3.Connection, client_id: str, action: str,
           payload: dict | None = None) -> int:
    ensure_schema(conn)
    if action not in ACTIONS:
        raise ValueError(f"invalid client action: {action}")
    cur = conn.execute("INSERT INTO agi_client_commands(client_id,action,payload_json,created_at) "
                       "VALUES(?,?,?,?)", (client_id, action,
                                           json.dumps(payload or {}, ensure_ascii=False),
                                           int(time.time())))
    conn.commit()
    return int(cur.lastrowid)


def pending(conn: sqlite3.Connection, client_id: str) -> list[dict]:
    ensure_schema(conn)
    rows = conn.execute("SELECT id,action,payload_json,created_at FROM agi_client_commands "
                        "WHERE client_id=? AND status='pending' ORDER BY id", (client_id,)).fetchall()
    keys = ("id", "action", "payload_json", "created_at")
    return [dict(zip(keys, row)) for row in rows]


def finish(conn: sqlite3.Connection, command_id: int, result: dict) -> bool:
    ensure_schema(conn)
    cur = conn.execute("UPDATE agi_client_commands SET status='done',result_json=?,finished_at=? "
                       "WHERE id=? AND status='pending'",
                       (json.dumps(result, ensure_ascii=False), int(time.time()), int(command_id)))
    conn.commit()
    return cur.rowcount > 0


def owner(conn: sqlite3.Connection, command_id: int) -> str:
    ensure_schema(conn)
    row = conn.execute("SELECT client_id FROM agi_client_commands WHERE id=?",
                       (int(command_id),)).fetchone()
    return str(row[0]) if row else ""
