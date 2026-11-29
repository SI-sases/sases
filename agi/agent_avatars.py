"""Per-agent avatar storage in the AGI database."""
from __future__ import annotations

import base64
import sqlite3
import time


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS agi_agent_avatars (agent_id TEXT PRIMARY KEY, data_url TEXT, updated_at INTEGER)")
    conn.commit()


def set_avatar(conn: sqlite3.Connection, agent_id: str, data_url: str) -> bool:
    ensure_schema(conn)
    if not data_url.startswith("data:image/"):
        return False
    if len(data_url) > 1_500_000:
        return False
    conn.execute("INSERT INTO agi_agent_avatars(agent_id,data_url,updated_at) VALUES(?,?,?) "
                 "ON CONFLICT(agent_id) DO UPDATE SET data_url=excluded.data_url,updated_at=excluded.updated_at",
                 (agent_id, data_url, int(time.time())))
    conn.commit()
    return True


def get_avatar(conn: sqlite3.Connection, agent_id: str) -> str:
    ensure_schema(conn)
    row = conn.execute("SELECT data_url FROM agi_agent_avatars WHERE agent_id=?", (agent_id,)).fetchone()
    return str(row[0]) if row else ""
