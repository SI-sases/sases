"""Unified read view for user / AI identity avatars."""
from __future__ import annotations

import sqlite3


def ensure(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS user_avatars (user_id INTEGER PRIMARY KEY, url TEXT, hash TEXT, updated_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS user_ai_avatars (user_id INTEGER PRIMARY KEY, url TEXT, hash TEXT, updated_at TEXT)")
    conn.execute(
        "CREATE VIEW IF NOT EXISTS identity_avatars AS "
        "SELECT 'user' AS identity_type, user_id AS identity_id, url, hash, updated_at FROM user_avatars "
        "UNION ALL "
        "SELECT 'ai' AS identity_type, user_id AS identity_id, url, hash, updated_at FROM user_ai_avatars"
    )
    conn.commit()


def get(conn: sqlite3.Connection, identity_type: str, identity_id: int) -> str:
    ensure(conn)
    row = conn.execute(
        "SELECT url FROM identity_avatars WHERE identity_type=? AND identity_id=?",
        (identity_type, identity_id)).fetchone()
    return str(row[0]) if row else ""
