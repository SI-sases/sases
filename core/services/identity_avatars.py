"""Unified identity avatar storage for users and the main AGI."""
from __future__ import annotations

import sqlite3


def ensure(conn: sqlite3.Connection) -> None:
    row = conn.execute("SELECT type FROM sqlite_master WHERE name='identity_avatars'").fetchone()
    if row and row[0] == "view":
        conn.execute("DROP VIEW identity_avatars")
        row = None
    conn.execute("CREATE TABLE IF NOT EXISTS user_avatars (user_id INTEGER PRIMARY KEY, url TEXT, hash TEXT, updated_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS user_ai_avatars (user_id INTEGER PRIMARY KEY, url TEXT, hash TEXT, updated_at TEXT)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS identity_avatars ("
        "identity_type TEXT NOT NULL, identity_id INTEGER NOT NULL, url TEXT, hash TEXT, updated_at TEXT, "
        "PRIMARY KEY(identity_type, identity_id))"
    )
    conn.execute(
        "INSERT OR IGNORE INTO identity_avatars(identity_type,identity_id,url,hash,updated_at) "
        "SELECT 'user',user_id,url,hash,updated_at FROM user_avatars"
    )
    conn.execute(
        "INSERT OR IGNORE INTO identity_avatars(identity_type,identity_id,url,hash,updated_at) "
        "SELECT 'ai',user_id,url,hash,updated_at FROM user_ai_avatars"
    )
    conn.commit()


def get(conn: sqlite3.Connection, identity_type: str, identity_id: int) -> str:
    ensure(conn)
    row = conn.execute(
        "SELECT url FROM identity_avatars WHERE identity_type=? AND identity_id=?",
        (identity_type, identity_id)).fetchone()
    return str(row[0]) if row else ""


def set(cur: sqlite3.Cursor, identity_type: str, identity_id: int,
        url: str, digest: str) -> None:
    ensure(cur.connection)
    cur.execute(
        "INSERT INTO identity_avatars(identity_type,identity_id,url,hash,updated_at) "
        "VALUES(?,?,?,?,datetime('now')) "
        "ON CONFLICT(identity_type,identity_id) DO UPDATE SET "
        "url=excluded.url,hash=excluded.hash,updated_at=excluded.updated_at",
        (identity_type, identity_id, url, digest))
