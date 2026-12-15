"""Persistent main-agent task graph, separate from chat history."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from core.db import db_cursor


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _loads(value, default):
    try:
        v = json.loads(value) if value else default
        return v if isinstance(v, type(default)) else default
    except Exception:
        return default


def create_task(conversation_id, run_id, title, root_goal="", parent_task_id=None,
                owner=None, depends_on=None, fingerprint=None) -> int:
    now = _now()
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT OR IGNORE INTO agent_tasks(conversation_id, run_id, parent_task_id, root_goal, "
            "title, status, owner, depends_on_json, artifacts_json, verification_json, fingerprint, "
            "created_at, updated_at) VALUES (?,?,?,?,?, 'pending', ?, ?, '[]', '[]', ?, ?, ?)",
            (int(conversation_id), int(run_id or 0), parent_task_id, root_goal, title, owner,
             json.dumps(depends_on or [], ensure_ascii=False), fingerprint, now, now),
        )
        if cur.lastrowid:
            return int(cur.lastrowid)
        row = cur.execute(
            "SELECT id FROM agent_tasks WHERE conversation_id=? AND run_id=? AND fingerprint=?",
            (int(conversation_id), int(run_id or 0), fingerprint),
        ).fetchone()
        return int(row["id"]) if row else 0


def update_task(task_id, status=None, owner=None, failure_type=None, next_action=None,
                artifacts=None, verification=None, retry_count=None):
    now = _now()
    with db_cursor(commit=True) as cur:
        cur.execute(
            "UPDATE agent_tasks SET status=COALESCE(?,status), owner=COALESCE(?,owner), "
            "failure_type=COALESCE(?,failure_type), next_action=COALESCE(?,next_action), "
            "artifacts_json=COALESCE(?,artifacts_json), verification_json=COALESCE(?,verification_json), "
            "retry_count=COALESCE(?,retry_count), updated_at=? WHERE id=?",
            (status, owner, failure_type, next_action,
             json.dumps(artifacts, ensure_ascii=False) if artifacts is not None else None,
             json.dumps(verification, ensure_ascii=False) if verification is not None else None,
             retry_count, now, int(task_id)),
        )
        return bool(cur.rowcount)


def list_tasks(conversation_id, run_id=None, status=None, limit=100):
    sql = "SELECT * FROM agent_tasks WHERE conversation_id=?"
    args = [int(conversation_id)]
    if run_id is not None:
        sql += " AND run_id=?"; args.append(int(run_id or 0))
    if status:
        sql += " AND status=?"; args.append(status)
    sql += " ORDER BY id ASC LIMIT ?"; args.append(max(1, min(int(limit), 500)))
    with db_cursor() as cur:
        rows = []
        for r in cur.execute(sql, args).fetchall():
            d = dict(r)
            d["depends_on"] = _loads(d.pop("depends_on_json", None), [])
            d["artifacts"] = _loads(d.pop("artifacts_json", None), [])
            d["verification"] = _loads(d.pop("verification_json", None), [])
            rows.append(d)
        return rows


def render(conversation_id, run_id=None) -> str:
    rows = [t for t in list_tasks(conversation_id, run_id) if t.get("status") not in ("completed", "cancelled")]
    if not rows:
        return ""
    lines = ["【任务图】"]
    for t in rows[:20]:
        line = "- #%s [%s] %s" % (t.get("id"), t.get("status"), str(t.get("title") or "")[:220])
        if t.get("owner"):
            line += " owner=" + str(t.get("owner"))
        if t.get("next_action"):
            line += " next=" + str(t.get("next_action"))[:120]
        if t.get("failure_type"):
            line += " error=" + str(t.get("failure_type"))
        lines.append(line)
    return "\n".join(lines)
