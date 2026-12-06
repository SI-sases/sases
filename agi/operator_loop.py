"""Session-level loop guard for the operator chat.

Sub-agent loop detection watches action hashes.  The operator needs a
different signal: the same command over an unchanged state with no progress.
"""
from __future__ import annotations

import json
import sqlite3
import time


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_operator_loops ("
        "session_id INTEGER, task_hash TEXT, count INTEGER, last_seen INTEGER, "
        "PRIMARY KEY(session_id, task_hash))"
    )
    conn.commit()


def observe(conn: sqlite3.Connection, session_id: int, payload: dict,
            threshold: int = 2) -> tuple[int, bool]:
    ensure_schema(conn)
    key = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    row = conn.execute(
        "SELECT count FROM agi_operator_loops WHERE session_id=? AND task_hash=?",
        (session_id, key)).fetchone()
    count = int(row[0]) + 1 if row else 1
    now = int(time.time())
    if row:
        conn.execute("UPDATE agi_operator_loops SET count=?,last_seen=? "
                     "WHERE session_id=? AND task_hash=?", (count, now, session_id, key))
    else:
        conn.execute("INSERT INTO agi_operator_loops(session_id,task_hash,count,last_seen) "
                     "VALUES(?,?,?,?)", (session_id, key, count, now))
    conn.commit()
    return count, count >= max(1, threshold)
