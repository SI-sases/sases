"""Periodic backlog source for continuous execution."""
from __future__ import annotations

import os
import sqlite3
import time

from . import backlog, optimization


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS agi_source_state (key TEXT PRIMARY KEY, last_run INTEGER)")
    conn.commit()


def refill(conn: sqlite3.Connection, interval: int = 3600) -> int:
    if os.environ.get("SASES_AUTO_OPTIMIZE_SOURCE", "1") != "1":
        return 0
    ensure_schema(conn)
    if backlog.list_status(conn, "queued", 1):
        return 0
    try:
        limit = int(os.environ.get("SASES_DAILY_OPTIMIZE_LIMIT", "3"))
    except ValueError:
        limit = 3
    day_start = int(time.time()) - int(time.time()) % 86400
    used = conn.execute(
        "SELECT COUNT(*) FROM agi_backlog WHERE goal LIKE '优化%' AND created_at>=?",
        (day_start,)).fetchone()[0]
    if limit > 0 and int(used) >= limit:
        return 0
    row = conn.execute("SELECT last_run FROM agi_source_state WHERE key='optimization'").fetchone()
    now = int(time.time())
    if row and now - int(row[0]) < max(60, interval):
        return 0
    created = optimization.enqueue(conn)
    conn.execute("INSERT INTO agi_source_state(key,last_run) VALUES('optimization',?) "
                 "ON CONFLICT(key) DO UPDATE SET last_run=excluded.last_run", (now,))
    conn.commit()
    return len(created)
