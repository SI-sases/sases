"""HTTP handlers for operator / backlog / verify routes.

Kept separate from the transport shell so `server.py` only handles auth and
dispatch.
"""
from __future__ import annotations

import sqlite3

from . import backlog, client_commands, clients, control, next_action, operator, operator_events, optimizer, scheduler, verify


def handle_get(handler, path: str) -> bool:
    db = handler.agi.db_path
    if path == "/clients" or path.startswith("/clients?"):
        conn = sqlite3.connect(db)
        try:
            from urllib.parse import parse_qs, urlparse
            tenant = parse_qs(urlparse(path).query).get("tenant_id", [""])[0]
            handler._send(200, {"clients": clients.list_clients(conn, tenant)})
        finally:
            conn.close()
        return True
    if path == "/clients/commands":
        conn = sqlite3.connect(db)
        try:
            client = getattr(handler, "client", {}) or {}
            handler._send(200, {"commands": client_commands.pending(conn, str(client.get("client_id") or ""))})
        finally:
            conn.close()
        return True
    if path == "/clients/audit" or path.startswith("/clients/audit?"):
        conn = sqlite3.connect(db)
        try:
            from urllib.parse import parse_qs, urlparse
            query = parse_qs(urlparse(path).query)
            cid = query.get("client_id", [""])[0]
            tenant = query.get("tenant_id", [""])[0]
            handler._send(200, {"audit": clients.audit_log(conn, cid, tenant_id=tenant)})
        finally:
            conn.close()
        return True
    if path == "/control/commands":
        conn = sqlite3.connect(db)
        try:
            handler._send(200, {"items": control.pending(conn)})
        finally:
            conn.close()
        return True
    if path == "/next-action":
        conn = sqlite3.connect(db)
        try:
            from urllib.parse import parse_qs, urlparse
            node_id = parse_qs(urlparse(path).query).get("node_id", [""])[0]
            handler._send(200, next_action.next_task(conn, node_id))
        finally:
            conn.close()
        return True
    if path.startswith("/optimizer/enqueue"):
        conn = sqlite3.connect(db)
        try:
            handler._send(200, {"ok": True, "created": scheduler.enqueue(conn)})
        finally:
            conn.close()
        return True
    if path.startswith("/optimizer/suggestions"):
        conn = sqlite3.connect(db)
        try:
            handler._send(200, optimizer.analyze(conn))
        finally:
            conn.close()
        return True
    if path.startswith("/operator/events"):
        from urllib.parse import parse_qs, urlparse
        sid = int(parse_qs(urlparse(path).query).get("session_id", ["0"])[0])
        conn = sqlite3.connect(db)
        try:
            handler._send(200, {"events": operator_events.list_for(conn, sid)})
        finally:
            conn.close()
        return True
    if path.startswith("/backlog"):
        conn = sqlite3.connect(db)
        try:
            rows = backlog.list_recent(conn, 100)
            for row in rows:
                try:
                    v = conn.execute(
                        "SELECT status,result_json FROM agi_verifications WHERE task_id=?",
                        (row["id"],)).fetchone()
                    row["verification"] = {"status": v[0], "result": v[1]} if v else None
                except Exception:
                    row["verification"] = None
            handler._send(200, {"backlog": rows})
        finally:
            conn.close()
        return True
    return False


def handle_post(handler, path: str, body: dict) -> bool:
    db = handler.agi.db_path
    if path == "/nodes/heartbeat":
        conn = sqlite3.connect(db)
        try:
            node_id = str(body.get("node_id") or "unknown")
            version = str(body.get("version") or "")
            health = str(body.get("health") or "ok")
            conn.execute(
                "INSERT INTO agi_nodes(node_id,scope,kind,role,version,health,last_seen) "
                "VALUES(?, 'fleet', 'cloud', 'sub', ?, ?, strftime('%s','now')) "
                "ON CONFLICT(node_id) DO UPDATE SET version=excluded.version,"
                "health=excluded.health,last_seen=excluded.last_seen",
                (node_id, version, health))
            conn.commit()
            handler._send(200, {"ok": True, "node_id": node_id})
        finally:
            conn.close()
        return True
    if path == "/clients/enrollment":
        conn = sqlite3.connect(db)
        try:
            code = clients.create_enrollment(conn, str(body.get("tenant_id") or "default"))
            handler._send(200, {"ok": True, "enrollment_code": code})
        finally:
            conn.close()
        return True
    if path == "/clients/enroll":
        conn = sqlite3.connect(db)
        try:
            result = clients.enroll(conn, str(body.get("enrollment_code") or ""),
                                    str(body.get("client_id") or ""),
                                    str(body.get("node_id") or ""),
                                    str(body.get("version") or ""))
            handler._send(200 if result.get("ok") else 400, result)
        finally:
            conn.close()
        return True
    if path.startswith("/clients/") and path.endswith("/commands"):
        parts = [p for p in path.split("/") if p]
        conn = sqlite3.connect(db)
        try:
            cid = client_commands.create(conn, parts[1], str(body.get("action") or ""), body.get("payload") or {})
            handler._send(200, {"ok": True, "command_id": cid})
        finally:
            conn.close()
        return True
    if path.startswith("/clients/commands/") and path.endswith("/finish"):
        parts = [p for p in path.split("/") if p]
        conn = sqlite3.connect(db)
        try:
            client = getattr(handler, "client", {}) or {}
            owner = client_commands.owner(conn, int(parts[2]))
            if client.get("client_id") and owner != client.get("client_id"):
                handler._send(403, {"ok": False, "error": "forbidden"})
                return True
            ok = client_commands.finish(conn, int(parts[2]), body)
            handler._send(200 if ok else 404, {"ok": ok})
        finally:
            conn.close()
        return True
    if path == "/clients/rotate":
        conn = sqlite3.connect(db)
        try:
            result = clients.rotate(conn, str(body.get("client_token") or ""))
            handler._send(200 if result.get("ok") else 401, result)
        finally:
            conn.close()
        return True
    if path == "/clients/heartbeat":
        conn = sqlite3.connect(db)
        try:
            result = clients.heartbeat(conn, str(body.get("client_token") or ""),
                                       str(body.get("version") or ""))
            handler._send(200 if result.get("ok") else 401, result)
        finally:
            conn.close()
        return True
    if path == "/control/command":
        conn = sqlite3.connect(db)
        try:
            cid = control.issue(conn, str(body.get("command") or ""),
                                str(body.get("scope") or ""), body.get("payload") or {},
                                str(body.get("issued_by") or "dsh"))
            handler._send(200, {"ok": True, "command_id": cid})
        except ValueError as exc:
            handler._send(400, {"ok": False, "error": str(exc)})
        finally:
            conn.close()
        return True
    if path.startswith("/control/commands/") and (path.endswith("/ack") or path.endswith("/result")):
        parts = [p for p in path.split("/") if p]
        conn = sqlite3.connect(db)
        try:
            if parts[-1] == "ack":
                ok = control.ack(conn, int(parts[2]))
            else:
                ok = control.finish(conn, int(parts[2]), body)
            handler._send(200 if ok else 404, {"ok": ok})
        finally:
            conn.close()
        return True
    if path.startswith("/next-action/") and path.endswith("/dispatch"):
        parts = [p for p in path.split("/") if p]
        conn = sqlite3.connect(db)
        try:
            task = backlog.get(conn, int(parts[1]))
            if not task or task.get("status") != "queued":
                handler._send(409, {"ok": False, "error": "not queued"})
                return True
            agent_id = scheduler._spawn(task)
            if not agent_id:
                backlog.set_status(conn, int(task["id"]), "blocked", reason="spawn_failed")
                next_action.mark(conn, int(task["id"]), "", "failed")
                handler._send(502, {"ok": False, "error": "spawn failed"})
                return True
            backlog.set_status(conn, int(task["id"]), "running", agent_id=agent_id)
            next_action.mark(conn, int(task["id"]), agent_id, "dispatched")
            handler._send(200, {"ok": True, "task_id": int(task["id"]), "agent_id": agent_id})
        finally:
            conn.close()
        return True
    if path == "/operator/chat":
        result = operator.chat(str(body.get("text") or ""),
                               int(body.get("session_id") or 0),
                               int(body.get("user_id") or 0),
                               int(body.get("conversation_id") or 0))
        handler._send(200, result)
        return True
    if path == "/optimization/task":
        conn = sqlite3.connect(db)
        try:
            tid = scheduler.enqueue_code_task(
                conn, str(body.get("goal") or "code optimization"),
                body.get("files") or [], body.get("steps") or [],
                body.get("tests") or None)
            handler._send(200, {"ok": True, "task_id": tid})
        finally:
            conn.close()
        return True
    if path.startswith("/verify/"):
        parts = path.strip("/").split("/")
        conn = sqlite3.connect(db)
        try:
            if len(parts) >= 3 and parts[2] == "begin":
                result = verify.begin(conn, int(parts[1]), body.get("files") or [])
            elif len(parts) >= 3 and parts[2] == "run":
                result = verify.verify(conn, int(parts[1]), body.get("tests") or None)
            else:
                result = {"ok": False, "error": "unknown verify action"}
            handler._send(200, result)
        finally:
            conn.close()
        return True
    if path.startswith("/backlog/"):
        parts = path.strip("/").split("/")
        if len(parts) >= 3 and parts[2] == "action":
            conn = sqlite3.connect(db)
            try:
                action = str(body.get("action") or "")
                ok = False
                if action == "priority":
                    ok = backlog.set_priority(conn, int(parts[1]), int(body.get("priority") or 0))
                elif action == "skip":
                    ok = backlog.skip(conn, int(parts[1]), str(body.get("reason") or "manual_skip"))
                elif action == "retry":
                    ok = backlog.retry(conn, int(parts[1]))
                elif action == "park":
                    ok = backlog.park(conn, int(parts[1]), str(body.get("reason") or "parked"))
                elif action == "cancel":
                    ok = backlog.skip(conn, int(parts[1]), "cancelled")
                handler._send(200 if ok else 404, {"ok": ok})
            finally:
                conn.close()
            return True
    if path == "/backlog":
        conn = sqlite3.connect(db)
        try:
            kwargs = {k: v for k, v in body.items() if k not in {"goal", "steps"}}
            task_id = backlog.add(conn, str(body.get("goal") or ""),
                                  body.get("steps") or [], **kwargs)
            handler._send(200, {"ok": True, "task_id": task_id})
        finally:
            conn.close()
        return True
    return False
