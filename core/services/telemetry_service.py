"""Append-only telemetry events; never executable commands."""
from __future__ import annotations
import json, time, uuid
from core.db import db_cursor

ALLOWED_TYPES = {"agent_started", "agent_stopped", "operation_done", "operation_failed",
                 "control_done", "control_failed", "heartbeat", "error", "feedback"}
SEVERITIES = {"info", "warning", "error"}

def _now(): return time.strftime("%Y-%m-%dT%H:%M:%S")

def ensure_schema():
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS telemetry_events (
            id TEXT PRIMARY KEY, tenant_id TEXT, device_id TEXT, user_id INTEGER,
            event_type TEXT NOT NULL, severity TEXT NOT NULL,
            payload TEXT, created_at TEXT NOT NULL)""")

def record(user_id: int, device_id: str, event_type: str, severity: str = "info",
           payload: dict | None = None, tenant_id: str = "") -> str:
    ensure_schema()
    if event_type not in ALLOWED_TYPES:
        raise ValueError("event_type not allowed")
    if severity not in SEVERITIES:
        raise ValueError("severity not allowed")
    eid = "tel_" + uuid.uuid4().hex[:16]
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO telemetry_events(id,tenant_id,device_id,user_id,event_type,severity,payload,created_at) VALUES (?,?,?,?,?,?,?,?)",
                    (eid, str(tenant_id or ""), str(device_id or ""), int(user_id), event_type,
                     severity, json.dumps(payload or {}, ensure_ascii=False), _now()))
    return eid

def list_events(user_id: int, device_id: str | None = None, limit: int = 50) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        if device_id:
            cur.execute("SELECT * FROM telemetry_events WHERE user_id=? AND device_id=? ORDER BY created_at DESC LIMIT ?",
                        (int(user_id), str(device_id), int(limit)))
        else:
            cur.execute("SELECT * FROM telemetry_events WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
                        (int(user_id), int(limit)))
        return [dict(r) for r in cur.fetchall()]
