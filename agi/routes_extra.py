"""HTTP handlers for operator / backlog / verify routes.

Kept separate from the transport shell so `server.py` only handles auth and
dispatch.
"""
from __future__ import annotations

import sqlite3

from . import backlog, operator, operator_events, optimization, optimizer, verify


def handle_get(handler, path: str) -> bool:
    db = handler.agi.db_path
    if path.startswith("/optimizer/enqueue"):
        conn = sqlite3.connect(db)
        try:
            handler._send(200, {"ok": True, "created": optimization.enqueue(conn)})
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
            tid = optimization.enqueue_code_task(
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
