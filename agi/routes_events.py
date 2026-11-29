"""POST /events ingestion."""
from __future__ import annotations

import json
import sqlite3

from . import escalation
from .protocol import Message


def handle_post(handler, path: str, body: dict) -> bool:
    if path != "/events":
        return False
    allowed = {k: body[k] for k in (
        "type", "node_id", "scope", "severity", "payload", "evidence",
        "requires_approval", "idempotency_key", "msg_id", "trace_id",
        "run_id", "parent_run_id", "created_at") if k in body}
    message = Message(**allowed)
    message.validate()
    handler.agi.record_event(message)
    conn = sqlite3.connect(handler.agi.db_path)
    health = "error" if message.severity in ("error", "critical") else "ok"
    version = str(message.payload.get("version") or "")
    conn.execute(
        "INSERT INTO agi_nodes(node_id,scope,kind,role,version,health,last_seen) VALUES(?,?,?,?,?,?,?) "
        "ON CONFLICT(node_id) DO UPDATE SET scope=excluded.scope,kind=excluded.kind,role=excluded.role,"
        "version=excluded.version,health=excluded.health,last_seen=excluded.last_seen",
        (message.node_id, message.scope, message.kind, "sub" if message.scope == "fleet" else "main",
         version, health, message.created_at))
    conn.commit()
    reason = str(message.payload.get("message") or "critical event")
    if message.severity == "critical":
        escalation.create_dedup(conn, message.node_id, reason,
                                evidence=json.dumps(message.evidence, ensure_ascii=False))
    elif message.severity not in ("error",):
        escalation.resolve_node_reason(conn, message.node_id, reason)
    conn.close()
    handler._send(200, {"ok": True, "msg_id": message.msg_id})
    return True
