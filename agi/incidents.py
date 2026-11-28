"""Failure incidents consumed by the main-AGI supervisor."""
from __future__ import annotations

import json
import sqlite3
import time

FAILURE_TYPES = {
    "login": ("login", "captcha", "unauthorized", "401", "403"),
    "quota": ("quota", "platform_limit", "upload limit", "每日上传"),
    "selector": ("selector", "not found", "timeout", "target", "element"),
    "transient": ("connection", "network", "temporary", "econn", "timeout"),
    "policy": ("policy", "forbidden", "blocked"),
    "data": ("invalid", "missing", "bad input", "empty"),
    "loop": ("duplicate_action", "loop_detected", "repeated action"),
    "stalled": ("stalled", "no progress", "heartbeat lost"),
}


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agi_incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent_id TEXT NOT NULL,
            node_id TEXT,
            goal TEXT,
            failure_type TEXT NOT NULL DEFAULT 'unknown',
            error TEXT,
            trace_id TEXT,
            status TEXT NOT NULL DEFAULT 'open',
            attempts INTEGER NOT NULL DEFAULT 0,
            repair_plan TEXT,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            closed_at INTEGER
        )
        """
    )
    conn.commit()


def classify(error: str) -> str:
    low = (error or "").lower()
    for name, words in FAILURE_TYPES.items():
        if any(word in low for word in words):
            return name
    return "unknown"


def create(conn: sqlite3.Connection, agent_id: str, node_id: str = "",
           goal: str = "", error: str = "", trace_id: str = "") -> int:
    ensure_schema(conn)
    now = int(time.time())
    cur = conn.execute(
        "INSERT INTO agi_incidents(agent_id,node_id,goal,failure_type,error,trace_id,status,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?, 'open', ?, ?)",
        (agent_id, node_id, goal, classify(error), error[:2000], trace_id, now, now),
    )
    conn.commit()
    return int(cur.lastrowid)


def list_open(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    return list_by_status(conn, "open", limit)


def list_by_status(conn: sqlite3.Connection, status: str, limit: int = 20) -> list[dict]:
    ensure_schema(conn)
    rows = conn.execute(
        "SELECT id,agent_id,node_id,goal,failure_type,error,trace_id,status,attempts,"
        "repair_plan,created_at,updated_at FROM agi_incidents WHERE status=? "
        "ORDER BY id ASC LIMIT ?", (status, max(1, min(limit, 100))),
    ).fetchall()
    keys = ("id", "agent_id", "node_id", "goal", "failure_type", "error", "trace_id",
            "status", "attempts", "repair_plan", "created_at", "updated_at")
    return [dict(zip(keys, row)) for row in rows]


def claim(conn: sqlite3.Connection, incident_id: int) -> bool:
    ensure_schema(conn)
    now = int(time.time())
    cur = conn.execute(
        "UPDATE agi_incidents SET status='diagnosing',updated_at=? WHERE id=? AND status='open'",
        (now, incident_id),
    )
    conn.commit()
    return cur.rowcount > 0


def diagnose(conn: sqlite3.Connection, incident_id: int, failure_type: str,
             plan: dict | None = None) -> bool:
    ensure_schema(conn)
    now = int(time.time())
    status = "escalated" if failure_type in {"login", "captcha", "policy"} else "diagnosed"
    cur = conn.execute(
        "UPDATE agi_incidents SET failure_type=?,status=?,repair_plan=?,updated_at=? WHERE id=?",
        (failure_type, status, json.dumps(plan or {}, ensure_ascii=False), now, incident_id),
    )
    conn.commit()
    return cur.rowcount > 0


def close(conn: sqlite3.Connection, incident_id: int, status: str = "resolved",
          plan: dict | None = None) -> bool:
    ensure_schema(conn)
    now = int(time.time())
    cur = conn.execute(
        "UPDATE agi_incidents SET status=?,repair_plan=?,updated_at=?,closed_at=? WHERE id=?",
        (status, json.dumps(plan or {}, ensure_ascii=False), now, now, incident_id),
    )
    conn.commit()
    return cur.rowcount > 0


def get(conn: sqlite3.Connection, incident_id: int) -> dict | None:
    ensure_schema(conn)
    row = conn.execute("SELECT * FROM agi_incidents WHERE id=?", (incident_id,)).fetchone()
    if not row:
        return None
    keys = [d[0] for d in conn.execute("SELECT * FROM agi_incidents LIMIT 0").description]
    return dict(zip(keys, row))


def set_status(conn: sqlite3.Connection, incident_id: int, status: str,
               attempts: int | None = None) -> bool:
    ensure_schema(conn)
    now = int(time.time())
    if attempts is None:
        cur = conn.execute("UPDATE agi_incidents SET status=?,updated_at=? WHERE id=?",
                           (status, now, incident_id))
    else:
        cur = conn.execute("UPDATE agi_incidents SET status=?,attempts=?,updated_at=? WHERE id=?",
                           (status, attempts, now, incident_id))
    conn.commit()
    return cur.rowcount > 0


def list_all(conn: sqlite3.Connection, limit: int = 100) -> list[dict]:
    ensure_schema(conn)
    rows = conn.execute(
        "SELECT id,agent_id,node_id,goal,failure_type,error,trace_id,status,attempts,"
        "repair_plan,created_at,updated_at FROM agi_incidents ORDER BY id DESC LIMIT ?",
        (max(1, min(limit, 500)),),
    ).fetchall()
    keys = ("id", "agent_id", "node_id", "goal", "failure_type", "error", "trace_id",
            "status", "attempts", "repair_plan", "created_at", "updated_at")
    return [dict(zip(keys, row)) for row in rows]
