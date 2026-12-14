"""Approval routes."""
from __future__ import annotations

import json
import sqlite3

from . import approvals, backlog


def handle_get(handler, path: str) -> bool:
    if not path.startswith("/approvals"):
        return False
    conn = sqlite3.connect(handler.agi.db_path)
    try:
        if path.startswith("/approvals/approved"):
            rows = approvals.list_by_status(conn, "allow")
        else:
            rows = approvals.list_pending(conn)
        handler._send(200, {"approvals": rows})
    finally:
        conn.close()
    return True


def handle_post(handler, path: str, body: dict) -> bool:
    if not path.startswith("/approvals"):
        return False
    conn = sqlite3.connect(handler.agi.db_path)
    try:
        if path == "/approvals":
            approval_id = approvals.create(
                conn, str(body.get("tool") or ""), body.get("args") or {},
                str(body.get("description") or ""), str(body.get("risk") or "high"),
                str(body.get("trace_id") or ""))
            handler._send(200, {"ok": True, "approval_id": approval_id})
        elif path == "/approvals/decide":
            approval_id = int(body.get("id") or 0)
            decision = str(body.get("decision") or "")
            row = conn.execute("SELECT tool,args_json FROM agi_approvals WHERE id=?",
                               (approval_id,)).fetchone()
            ok = approvals.decide(conn, approval_id, decision,
                                  str(body.get("decided_by") or "commander"))
            if ok and row and str(row[0]) == "backlog.execute":
                try:
                    _args = json.loads(row[1] or "{}")
                    _task_id = int(_args.get("task_id") or 0)
                    if _task_id:
                        backlog.set_status(
                            conn, _task_id, "queued" if decision == "allow" else "skipped",
                            reason="" if decision == "allow" else "approval_denied",
                            approval_id=approval_id)
                except Exception as exc:
                    print("[approval] backlog sync failed: " + str(exc), flush=True)
            write_result = None
            if ok and decision == "allow" and row and (
                    str(row[0]).startswith("fs.") or str(row[0]) in {"shell.write", "office.write", "fs"}):
                try:
                    args = json.loads(row[1] or "{}")
                    args["_approved"] = True
                    write_result = handler.agi.registry.invoke("main", str(row[0]), args)
                    if write_result.get("ok"):
                        approvals.mark_executed(conn, approval_id)
                except Exception as exc:  # noqa: BLE001
                    write_result = {"ok": False, "error": str(exc)}
            handler._send(200 if ok else 409, {"ok": ok, "write_result": write_result})
        elif path == "/approvals/executed":
            ok = approvals.mark_executed(conn, int(body.get("id") or 0))
            handler._send(200 if ok else 409, {"ok": ok})
        else:
            handler._send(404, {"error": "not found"})
    finally:
        conn.close()
    return True
