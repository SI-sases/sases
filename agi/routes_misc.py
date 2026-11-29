"""Misc read routes: notifications, escalations, leader, nodes, events."""
from __future__ import annotations

import sqlite3
from urllib.parse import parse_qs, urlparse

from . import escalation, feedback, handoff, incidents, leader, notifications, platform_quota


def handle_get(handler, path: str) -> bool:
    if path == "/handoff/pending":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            handler._send(200, {"items": handoff.pending(conn)})
        finally:
            conn.close()
        return True
    if path == "/feedback":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            handler._send(200, feedback.summary(conn))
        finally:
            conn.close()
        return True
    if path.startswith("/feedback/pending"):
        from urllib.parse import parse_qs, urlparse
        channel = parse_qs(urlparse(path).query).get("channel", ["dsh"])[0]
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            items = feedback.pending(conn, channel)
            handler._send(200, {"items": items})
            feedback.mark_delivered(conn, [int(i["id"]) for i in items], channel)
        finally:
            conn.close()
        return True
    if path.startswith("/platform/quota"):
        platform = (parse_qs(urlparse(path).query).get("platform", [None])[0] or "").lower()
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            rows = platform_quota.list_active(conn)
            if platform:
                rows = [r for r in rows if r["platform"] == platform]
            handler._send(200, {"quota": rows})
        finally:
            conn.close()
        return True
    if path.startswith("/notifications"):
        q = parse_qs(urlparse(path).query)
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            cid = q.get("conversation_id", [None])[0]
            rows = notifications.list_after(
                conn, int(q.get("after", ["0"])[0]),
                int(cid) if cid not in (None, "") else None)
            handler._send(200, {"notifications": rows})
        finally:
            conn.close()
        return True
    if path.startswith("/escalations"):
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            handler._send(200, {"escalations": escalation.list_open(conn)})
        finally:
            conn.close()
        return True
    if path.startswith("/leader"):
        scope = parse_qs(urlparse(path).query).get("scope", ["local"])[0]
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            handler._send(200, {"leader": leader.status(conn, scope)})
        finally:
            conn.close()
        return True
    if path.startswith("/nodes"):
        conn = sqlite3.connect(handler.agi.db_path)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute("SELECT * FROM agi_nodes ORDER BY last_seen DESC").fetchall()
            handler._send(200, {"nodes": [dict(r) for r in rows]})
        finally:
            conn.close()
        return True
    if path.startswith("/events"):
        limit = int(parse_qs(urlparse(path).query).get("limit", ["50"])[0])
        conn = sqlite3.connect(handler.agi.db_path)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT id,node_id,type,severity,message,created_at FROM agi_events ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 500)),)).fetchall()
            handler._send(200, {"events": [dict(r) for r in rows]})
        finally:
            conn.close()
        return True
    return False


def handle_post(handler, path: str, body: dict) -> bool:
    if path.startswith("/leader/"):
        action = path.rsplit("/", 1)[-1]
        scope = str(body.get("scope") or "local")
        owner = str(body.get("owner") or "")
        ttl = int(body.get("ttl") or 60)
        if not owner:
            handler._send(400, {"error": "owner is required"})
            return True
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            if action == "acquire":
                ok = leader.acquire(conn, scope, owner, ttl)
            elif action == "renew":
                ok = leader.renew(conn, scope, owner, ttl)
            elif action == "release":
                ok = leader.release(conn, scope, owner)
            else:
                handler._send(404, {"error": "not found"})
                return True
            current = leader.status(conn, scope)
        finally:
            conn.close()
        handler._send(200 if ok else 409, {"ok": ok, "leader": current})
        return True
    if path == "/escalations":
        import json
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            reason = str(body.get("reason") or "agent failure")
            eid = escalation.create(conn, str(body.get("node_id") or "local"), reason,
                                    str(body.get("severity") or "high"),
                                    json.dumps(body.get("evidence") or {}, ensure_ascii=False))
            notifications.create_dedup(conn, "⚠️ " + reason,
                                       body.get("conversation_id"),
                                       str(body.get("severity") or "high"))
            handler._send(200, {"ok": True, "escalation_id": eid})
        finally:
            conn.close()
        return True
    if path == "/observe":
        handler._send(200, handler.agi.run_once())
        return True
    if path == "/escalations/resolve":
        ids = [int(i) for i in (body.get("ids") or [])]
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            resolved = sum(1 for i in ids if escalation.resolve(conn, i))
            handler._send(200, {"ok": True, "resolved": resolved})
        finally:
            conn.close()
        return True
    if path.startswith("/escalations/") and path.endswith("/resolve"):
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 2:
            conn = sqlite3.connect(handler.agi.db_path)
            try:
                ok = escalation.resolve(conn, int(parts[1]))
                handler._send(200 if ok else 404, {"ok": ok})
            finally:
                conn.close()
            return True
    if path.startswith("/handoff/") and path.endswith("/claim"):
        parts = [p for p in path.split("/") if p]
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            ok = handoff.claim(conn, int(parts[1]), str(body.get("owner") or "local-sases"),
                               int(body.get("ttl") or 300))
            handler._send(200 if ok else 409, {"ok": ok})
        finally:
            conn.close()
        return True
    if path.startswith("/handoff/") and path.endswith(("/resolve", "/fail")):
        parts = [p for p in path.split("/") if p]
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            status = "succeeded" if parts[-1] == "resolve" else "failed"
            ok = handoff.finish(conn, int(parts[1]), status)
            if status == "succeeded":
                row = conn.execute("SELECT incident_id FROM agi_incident_handoff WHERE id=?",
                                   (int(parts[1]),)).fetchone()
                if row:
                    incidents.close(conn, int(row[0]), "resolved")
            else:
                row = conn.execute("SELECT incident_id FROM agi_incident_handoff WHERE id=?",
                                   (int(parts[1]),)).fetchone()
                if row:
                    inc = incidents.get(conn, int(row[0])) or {}
                    feedback.publish(conn, inc.get("conversation_id"),
                                     incident_id=int(row[0]),
                                     correlation_id=str(inc.get("correlation_id") or ""))
            handler._send(200, {"ok": ok})
        finally:
            conn.close()
        return True
    if path == "/feedback/report":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            client = getattr(handler, "client", {}) or {}
            fid = feedback.report(conn, str(body.get("node_id") or client.get("node_id") or "unknown"),
                                  str(body.get("message") or "node unhealthy"),
                                  str(body.get("severity") or "high"),
                                  str(body.get("correlation_id") or ""),
                                  str(client.get("client_id") or body.get("client_id") or ""),
                                  str(client.get("tenant_id") or body.get("tenant_id") or ""))
            handler._send(200, {"ok": True, "feedback_id": fid})
        finally:
            conn.close()
        return True
    if path == "/feedback/ack":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            ids = [int(i) for i in (body.get("ids") or [])]
            handler._send(200, {"ok": True, "acked": feedback.ack(conn, ids)})
        finally:
            conn.close()
        return True
    if path == "/notifications/read":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            notifications.mark_read(conn, [int(i) for i in (body.get("ids") or [])])
            handler._send(200, {"ok": True})
        finally:
            conn.close()
        return True
    return False
