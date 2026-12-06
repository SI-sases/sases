"""L2 -> L3 handoff queue for local SASES."""
from __future__ import annotations

import sqlite3
import time

LOCAL_CAPABLE = {"selector", "context", "tool_bug", "unknown", "loop", "transient"}


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_incident_handoff ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, correlation_id TEXT, incident_id INTEGER, "
        "agent_id TEXT, goal TEXT, failure_type TEXT, error TEXT, trace_id TEXT, "
        "required_capability TEXT, task_json TEXT, context_json TEXT, status TEXT NOT NULL DEFAULT 'pending', "
        "claimed_by TEXT, lease_until INTEGER, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL)"
    )
    cols = {row[1] for row in conn.execute("PRAGMA table_info(agi_incident_handoff)")}
    for name in ("task_json", "context_json"):
        if name not in cols:
            conn.execute(f"ALTER TABLE agi_incident_handoff ADD COLUMN {name} TEXT")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uniq_handoff_correlation "
        "ON agi_incident_handoff(correlation_id) WHERE correlation_id IS NOT NULL"
    )
    conn.commit()


def should_offer(incident: dict) -> bool:
    return str(incident.get("failure_type") or "") in LOCAL_CAPABLE


def create(conn: sqlite3.Connection, incident: dict) -> int:
    ensure_schema(conn)
    corr = str(incident.get("correlation_id") or f"incident:{incident['id']}")
    row = conn.execute("SELECT id FROM agi_incident_handoff WHERE correlation_id=?", (corr,)).fetchone()
    if row:
        return int(row[0])
    from . import agents
    agent = agents.get_agent(conn, str(incident.get("agent_id") or "")) or {}
    now = int(time.time())
    cur = conn.execute(
        "INSERT INTO agi_incident_handoff(correlation_id,incident_id,agent_id,goal,failure_type,"
        "error,trace_id,required_capability,task_json,context_json,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (corr, int(incident["id"]), str(incident.get("agent_id") or ""),
         str(incident.get("goal") or ""), str(incident.get("failure_type") or ""),
         str(incident.get("error") or ""), str(incident.get("trace_id") or ""),
         "local_tools", str(agent.get("task_json") or "{}"),
         str(agent.get("context_json") or "{}"), now, now))
    conn.commit()
    return int(cur.lastrowid)


def pending(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    ensure_schema(conn)
    now = int(time.time())
    rows = conn.execute(
        "SELECT id,correlation_id,incident_id,agent_id,goal,failure_type,error,trace_id,"
        "required_capability,task_json,context_json,status,claimed_by,lease_until,created_at "
        "FROM agi_incident_handoff WHERE status='pending' OR (status='claimed' AND lease_until<?) "
        "ORDER BY id LIMIT ?", (now, max(1, min(limit, 100)))).fetchall()
    keys = ("id", "correlation_id", "incident_id", "agent_id", "goal", "failure_type",
            "error", "trace_id", "required_capability", "task_json", "context_json",
            "status", "claimed_by", "lease_until", "created_at")
    return [dict(zip(keys, row)) for row in rows]


def claim(conn: sqlite3.Connection, handoff_id: int, owner: str, ttl: int = 300) -> bool:
    ensure_schema(conn)
    now = int(time.time())
    cur = conn.execute(
        "UPDATE agi_incident_handoff SET status='claimed',claimed_by=?,lease_until=?,updated_at=? "
        "WHERE id=? AND (status='pending' OR (status='claimed' AND lease_until<?))",
        (owner, now + ttl, now, int(handoff_id), now))
    conn.commit()
    return cur.rowcount > 0


def finish(conn: sqlite3.Connection, handoff_id: int, status: str) -> bool:
    ensure_schema(conn)
    if status not in {"succeeded", "failed", "escalated"}:
        raise ValueError("invalid handoff status")
    cur = conn.execute(
        "UPDATE agi_incident_handoff SET status=?,lease_until=NULL,updated_at=? WHERE id=?",
        (status, int(time.time()), int(handoff_id)))
    conn.commit()
    return cur.rowcount > 0
