"""Persist child-run evidence and produce grouped reports."""
from __future__ import annotations

import json

from ..db import db_cursor
from .agent_evidence import aggregate, score


def save(ev, run_id=None):
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO agent_evidence(schema_version,child_run_id,run_id,role,task_type,status,success,"
            "duration_ms,tool_calls,tool_errors,tokens,artifacts,failure_type,summary,root_cause,score)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (int(ev.get("schema_version", 1)), str(ev.get("child_run_id", "")), run_id,
             ev.get("role", ""), ev.get("task_type", "general"), ev.get("status", ""),
             1 if ev.get("success") else 0, int(ev.get("duration_ms", 0)),
             int(ev.get("tool_calls", 0)), int(ev.get("tool_errors", 0)),
             int(ev.get("tokens", 0)), json.dumps(ev.get("artifacts", []), ensure_ascii=False),
             ev.get("failure_type", ""), ev.get("summary", ""), ev.get("root_cause", ""), score(ev)))
        return cur.lastrowid


def list_evidence(role=None, task_type=None, limit=500):
    sql = "SELECT * FROM agent_evidence"
    args = []
    where = []
    if role:
        where.append("role=?")
        args.append(role)
    if task_type:
        where.append("task_type=?")
        args.append(task_type)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(max(1, min(int(limit), 2000)))
    with db_cursor() as cur:
        cur.execute(sql, args)
        rows = [dict(r) for r in cur.fetchall()]
    for r in rows:
        try:
            r["artifacts"] = json.loads(r.get("artifacts") or "[]")
        except Exception:
            r["artifacts"] = []
        r["success"] = bool(r.get("success"))
    return rows


def report(role=None, task_type=None, limit=2000):
    return aggregate(list_evidence(role=role, task_type=task_type, limit=limit))


def save_run(run):
    """Persist one supervisor/child run as standard evidence."""
    from .agent_evidence import build_evidence
    status = str(run.get("status") or "")
    ev = build_evidence(
        child_run_id=run.get("id", ""),
        role=run.get("supervisor_id") or run.get("role") or "supervisor",
        task_type=run.get("task_type") or "general",
        status=status,
        success=status == "completed",
        tokens=int(run.get("budget_tokens") or 0),
        failure_type="" if status == "completed" else status,
        summary=str(run.get("goal") or "")[:200],
    )
    return save(ev, run_id=run.get("id"))
