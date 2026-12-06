"""Persistent operator chat sessions."""
from __future__ import annotations

import sqlite3
import time


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agi_operator_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            goal TEXT,
            status TEXT NOT NULL DEFAULT 'active',
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agi_operator_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            text TEXT,
            created_at INTEGER NOT NULL
        )
        """
    )
    conn.commit()


def create(conn: sqlite3.Connection, user_id: int = 0, goal: str = "") -> int:
    ensure_schema(conn)
    now = int(time.time())
    cur = conn.execute(
        "INSERT INTO agi_operator_sessions(user_id,goal,status,created_at,updated_at) "
        "VALUES(?,?,'active',?,?)", (user_id, goal, now, now))
    conn.commit()
    return int(cur.lastrowid)


def get_or_create(conn: sqlite3.Connection, session_id: int, user_id: int = 0) -> int:
    ensure_schema(conn)
    if session_id:
        row = conn.execute("SELECT id FROM agi_operator_sessions WHERE id=?", (session_id,)).fetchone()
        if row:
            return int(row[0])
    if user_id:
        row = conn.execute("SELECT id FROM agi_operator_sessions WHERE user_id=? ORDER BY id DESC LIMIT 1",
                           (user_id,)).fetchone()
        if row:
            return int(row[0])
    return create(conn, user_id)


def message(conn: sqlite3.Connection, session_id: int, role: str, text: str) -> None:
    ensure_schema(conn)
    now = int(time.time())
    conn.execute("INSERT INTO agi_operator_messages(session_id,role,text,created_at) VALUES(?,?,?,?)",
                 (session_id, role, text, now))
    conn.execute("UPDATE agi_operator_sessions SET updated_at=? WHERE id=?", (now, session_id))
    conn.commit()


def messages(conn: sqlite3.Connection, session_id: int, limit: int = 50) -> list[dict]:
    ensure_schema(conn)
    rows = conn.execute(
        "SELECT id,role,text,created_at FROM agi_operator_messages WHERE session_id=? "
        "ORDER BY id DESC LIMIT ?", (session_id, max(1, min(limit, 200)))).fetchall()
    keys = ("id", "role", "text", "created_at")
    return [dict(zip(keys, row)) for row in reversed(rows)]
