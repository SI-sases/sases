"""Local runtime availability and offline queue gating."""
from __future__ import annotations

import sqlite3
import time

LOCAL_NODES = ("local", "desktop")


def _heartbeat(conn: sqlite3.Connection) -> int:
    try:
        row = conn.execute(
            "SELECT last_seen FROM agi_local_heartbeat WHERE node_id='local'").fetchone()
        return int(row[0]) if row else 0
    except Exception:
        return 0


def local_online(conn: sqlite3.Connection, max_age: int = 120) -> bool:
    seen = _heartbeat(conn)
    return bool(seen and int(time.time()) - seen <= max_age)


def park_offline_queued(conn: sqlite3.Connection, max_age: int = 120) -> int:
    from . import agents
    agents.ensure_schema(conn)
    if local_online(conn, max_age):
        return 0
    now = int(time.time())
    cur = conn.execute(
        "UPDATE agi_agents SET status='blocked',progress='local_offline',updated_at=? "
        "WHERE status='queued' AND node_id IN ('local','desktop')", (now,))
    conn.commit()
    return int(cur.rowcount)


def restore_offline_queued(conn: sqlite3.Connection) -> int:
    from . import agents
    agents.ensure_schema(conn)
    if not local_online(conn):
        return 0
    now = int(time.time())
    cur = conn.execute(
        "UPDATE agi_agents SET status='queued',progress='restored',updated_at=? "
        "WHERE status='blocked' AND progress='local_offline' "
        "AND node_id IN ('local','desktop')", (now,))
    conn.commit()
    return int(cur.rowcount)
