"""Durable per-agent tool trace for main-AGI supervision."""
from __future__ import annotations

import json
import sqlite3
import time


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agi_agent_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent_id TEXT NOT NULL,
            seq INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            tool TEXT,
            args_json TEXT,
            result_json TEXT,
            incident_id INTEGER,
            action_hash TEXT,
            state_hash TEXT,
            progress_hash TEXT,
            created_at INTEGER NOT NULL
        )
        """
    )
    cols = {row[1] for row in conn.execute("PRAGMA table_info(agi_agent_events)")}
    if "incident_id" not in cols:
        conn.execute("ALTER TABLE agi_agent_events ADD COLUMN incident_id INTEGER")
    for name in ("action_hash", "state_hash", "progress_hash"):
        if name not in cols:
            conn.execute(f"ALTER TABLE agi_agent_events ADD COLUMN {name} TEXT")
    conn.commit()


def add(conn: sqlite3.Connection, agent_id: str, seq: int, event_type: str,
        tool: str = "", args: dict | None = None, result: dict | None = None,
        action_hash: str = "", state_hash: str = "", progress_hash: str = "",
        incident_id: int | None = None) -> int:
    ensure_schema(conn)
    cur = conn.execute(
        "INSERT INTO agi_agent_events(agent_id,seq,event_type,tool,args_json,result_json,"
        "incident_id,action_hash,state_hash,progress_hash,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (agent_id, int(seq), event_type, tool,
         json.dumps(args or {}, ensure_ascii=False),
         json.dumps(result or {}, ensure_ascii=False),
         incident_id, action_hash, state_hash, progress_hash, int(time.time())),
    )
    conn.commit()
    return int(cur.lastrowid)


def list_for(conn: sqlite3.Connection, agent_id: str, limit: int = 200) -> list[dict]:
    ensure_schema(conn)
    rows = conn.execute(
        "SELECT id,seq,event_type,tool,args_json,result_json,incident_id,action_hash,state_hash,"
        "progress_hash,created_at FROM agi_agent_events WHERE agent_id=? ORDER BY seq ASC,id ASC LIMIT ?",
        (agent_id, max(1, min(limit, 500))),
    ).fetchall()
    keys = ("id", "seq", "event_type", "tool", "args_json", "result_json", "incident_id",
            "action_hash", "state_hash", "progress_hash", "created_at")
    return [dict(zip(keys, row)) for row in rows]


def link_incident(conn: sqlite3.Connection, agent_id: str, incident_id: int) -> int:
    ensure_schema(conn)
    cur = conn.execute("UPDATE agi_agent_events SET incident_id=? WHERE agent_id=? AND incident_id IS NULL",
                       (incident_id, agent_id))
    conn.commit()
    return cur.rowcount
