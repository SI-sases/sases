"""Failure feedback for root/child agent repair."""
from __future__ import annotations
import json
from ..db import db_cursor


def classify(text):
    low = str(text or "").lower()
    if any(k in low for k in (".env", "users.db", "permission", "denied")):
        return "tool_policy"
    if any(k in low for k in ("not found", "不存在", "路径")):
        return "path_error"
    if any(k in low for k in ("timeout", "超时")):
        return "timeout"
    if any(k in low for k in ("schema", "no column", "column")):
        return "schema_mismatch"
    if any(k in low for k in ("missing", "缺少")):
        return "data_missing"
    return "child_failure"


def record(run_id, child_run_id=None, role="", failure_type="", severity="P1",
           evidence=None, root_cause="", proposal="", status="open"):
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO agent_feedback(run_id,child_run_id,role,failure_type,severity,evidence,"
                    "root_cause,proposal,status) VALUES (?,?,?,?,?,?,?,?,?)",
                    (run_id, child_run_id, role, failure_type or "child_failure", severity,
                     json.dumps(evidence or {}, ensure_ascii=False), root_cause, proposal, status))
        return cur.lastrowid


def list_items(status=None, limit=100):
    with db_cursor() as cur:
        if status:
            cur.execute("SELECT * FROM agent_feedback WHERE status=? ORDER BY id DESC LIMIT ?", (status, int(limit)))
        else:
            cur.execute("SELECT * FROM agent_feedback ORDER BY id DESC LIMIT ?", (int(limit),))
        return [dict(r) for r in cur.fetchall()]


def update_status(feedback_id, status):
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE agent_feedback SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (status, int(feedback_id)))
        return cur.rowcount > 0
