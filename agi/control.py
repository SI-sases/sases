"""DSH -> local SASES control commands (monitor/command only)."""
from __future__ import annotations

import json
import sqlite3
import time

COMMANDS = {"pause", "resume", "set_priority", "reprioritize", "drain_node",
            "request_report", "retry_failed", "resolve_incident", "request_handoff"}


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_control_command ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, command TEXT NOT NULL, scope TEXT, "
        "payload_json TEXT, status TEXT NOT NULL DEFAULT 'pending', issued_by TEXT, "
        "issued_at INTEGER NOT NULL, acked_at INTEGER, result_json TEXT)"
    )
    conn.commit()


def issue(conn: sqlite3.Connection, command: str, scope: str = "", payload: dict | None = None,
          issued_by: str = "dsh") -> int:
    ensure_schema(conn)
    if command not in COMMANDS:
        raise ValueError(f"invalid command: {command}")
    if command in {"pause", "drain_node"} and not payload:
        raise ValueError(f"{command} requires payload/reason")
    cur = conn.execute(
        "INSERT INTO agi_control_command(command,scope,payload_json,status,issued_by,issued_at) "
        "VALUES(?,?,?,'pending',?,?)",
        (command, scope, json.dumps(payload or {}, ensure_ascii=False), issued_by, int(time.time())))
    conn.commit()
    return int(cur.lastrowid)


def pending(conn: sqlite3.Connection, limit: int = 50) -> list[dict]:
    ensure_schema(conn)
    rows = conn.execute(
        "SELECT id,command,scope,payload_json,status,issued_by,issued_at "
        "FROM agi_control_command WHERE status='pending' ORDER BY id LIMIT ?", (limit,)).fetchall()
    keys = ("id", "command", "scope", "payload_json", "status", "issued_by", "issued_at")
    return [dict(zip(keys, row)) for row in rows]


def ack(conn: sqlite3.Connection, command_id: int) -> bool:
    ensure_schema(conn)
    cur = conn.execute("UPDATE agi_control_command SET status='acked',acked_at=? "
                       "WHERE id=? AND status='pending'", (int(time.time()), int(command_id)))
    conn.commit()
    return cur.rowcount > 0


def finish(conn: sqlite3.Connection, command_id: int, result: dict | None = None) -> bool:
    ensure_schema(conn)
    cur = conn.execute("UPDATE agi_control_command SET status='applied',result_json=? "
                       "WHERE id=?", (json.dumps(result or {}, ensure_ascii=False), int(command_id)))
    conn.commit()
    return cur.rowcount > 0
