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
    elif message.severity == "error":
        # Repeated frontend/node errors become one deduped escalation + incident.
        cutoff = int(message.created_at) - 600
        row = conn.execute(
            "SELECT COUNT(*) FROM agi_events WHERE node_id=? AND severity='error' "
            "AND created_at>=?", (message.node_id, cutoff)).fetchone()
        if row and int(row[0]) >= 3:
            esc = escalation.create_dedup(
                conn, message.node_id, "repeated node errors: " + message.node_id,
                severity="high", evidence=json.dumps(message.evidence, ensure_ascii=False))
            try:
                from . import incidents
                incidents.create(conn, "node:" + message.node_id, node_id=message.node_id,
                                 goal="repeated frontend errors", error=reason,
                                 signal={"count": int(row[0]), "reason": reason},
                                 escalation_id=esc)
            except Exception as exc:
                print("[events] incident create failed: " + str(exc))
    else:
        escalation.resolve_node_all(conn, message.node_id)
        try:
            from . import incidents
            for inc in conn.execute(
                    "SELECT id FROM agi_incidents WHERE agent_id=? AND status IN ('open','escalated')",
                    ("node:" + message.node_id,)).fetchall():
                incidents.close(conn, int(inc[0]), "resolved")
        except Exception as exc:
            print("[events] incident close failed: " + str(exc))
    conn.close()
    handler._send(200, {"ok": True, "msg_id": message.msg_id})
    return True
