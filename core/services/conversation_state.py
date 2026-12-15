"""Structured per-conversation checkpoint used by the main agent."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from core.db import db_cursor


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _loads(value, default):
    if not value:
        return default
    try:
        data = json.loads(value)
        return data if isinstance(data, type(default)) else default
    except Exception:
        return default


def get(conversation_id, run_id=None) -> dict | None:
    key = int(run_id or 0)
    with db_cursor() as cur:
        row = cur.execute(
            "SELECT * FROM conversation_checkpoints WHERE conversation_id=? AND run_id=?",
            (int(conversation_id), key),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    for field in ("constraints", "decisions", "completed", "in_progress", "blocked",
                  "open_questions", "artifacts", "next_actions"):
        d[field] = _loads(d.get(field + "_json"), [])
    return d


def render(checkpoint: dict | None) -> str:
    if not checkpoint:
        return ""
    lines = ["【结构化检查点】"]
    if checkpoint.get("goal"):
        lines.append("目标：" + str(checkpoint["goal"])[:500])
    if checkpoint.get("summary"):
        lines.append("摘要：" + str(checkpoint["summary"])[:800])
    for label, field in (("约束", "constraints"), ("已做决定", "decisions"),
                         ("已完成", "completed"), ("进行中", "in_progress"),
                         ("阻塞", "blocked"), ("未决问题", "open_questions"),
                         ("产物", "artifacts"), ("下一步", "next_actions")):
        values = checkpoint.get(field) or []
        if values:
            lines.append("【" + label + "】")
            lines.extend("- " + str(v)[:300] for v in values[:8])
    return "\n".join(lines)


def _active_goal(conversation_id):
    with db_cursor() as cur:
        row = cur.execute(
            "SELECT goal FROM agent_goals WHERE conversation_id=? AND status='active' "
            "ORDER BY id DESC LIMIT 1", (int(conversation_id),),
        ).fetchone()
    return str(row["goal"]) if row else ""


def _todo_state(conversation_id, run_id):
    try:
        from . import todo_service
        todos = todo_service.get(conversation_id, run_id)
        if not todos:
            todos = todo_service.latest(conversation_id)
    except Exception:
        todos = []
    completed = [str(t.get("content")) for t in todos if t.get("status") == "completed"]
    in_progress = [str(t.get("content")) for t in todos if t.get("status") == "in_progress"]
    pending = [str(t.get("content")) for t in todos if t.get("status") not in ("completed", "in_progress")]
    return completed, in_progress, pending


def _open_questions(conversation_id):
    try:
        with db_cursor() as cur:
            rows = cur.execute(
                "SELECT question FROM agent_questions WHERE conversation_id=? AND status='pending' "
                "ORDER BY id DESC LIMIT 10", (int(conversation_id),),
            ).fetchall()
        return [str(r["question"]) for r in rows if r["question"]]
    except Exception:
        return []


def _artifacts(run_id):
    if not run_id:
        return []
    try:
        with db_cursor() as cur:
            rows = cur.execute(
                "SELECT path FROM agent_artifacts WHERE run_id=? AND path IS NOT NULL "
                "ORDER BY id DESC LIMIT 10", (int(run_id),),
            ).fetchall()
        return [str(r["path"]) for r in rows if r["path"]]
    except Exception:
        return []


def refresh(conversation_id, run_id=None, summary=None, covered_until_message_id=None) -> dict:
    key = int(run_id or 0)
    existing = get(conversation_id, key) or {}
    completed, in_progress, pending = _todo_state(conversation_id, key)
    goal = _active_goal(conversation_id) or existing.get("goal") or ""
    data = {
        "goal": goal,
        "summary": summary if summary is not None else existing.get("summary") or "",
        "constraints": existing.get("constraints") or [],
        "decisions": existing.get("decisions") or [],
        "completed": completed,
        "in_progress": in_progress,
        "blocked": existing.get("blocked") or [],
        "open_questions": _open_questions(conversation_id),
        "artifacts": _artifacts(run_id),
        "next_actions": pending,
        "covered_until_message_id": covered_until_message_id if covered_until_message_id is not None
                                      else existing.get("covered_until_message_id"),
        "version": int(existing.get("version") or 0) + 1,
        "updated_at": _now(),
    }
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO conversation_checkpoints(conversation_id, run_id, goal, summary, "
            "constraints_json, decisions_json, completed_json, in_progress_json, blocked_json, "
            "open_questions_json, artifacts_json, next_actions_json, covered_until_message_id, "
            "version, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(conversation_id, run_id) DO UPDATE SET goal=excluded.goal, summary=excluded.summary, "
            "constraints_json=excluded.constraints_json, decisions_json=excluded.decisions_json, "
            "completed_json=excluded.completed_json, in_progress_json=excluded.in_progress_json, "
            "blocked_json=excluded.blocked_json, open_questions_json=excluded.open_questions_json, "
            "artifacts_json=excluded.artifacts_json, next_actions_json=excluded.next_actions_json, "
            "covered_until_message_id=excluded.covered_until_message_id, version=excluded.version, "
            "updated_at=excluded.updated_at",
            (int(conversation_id), key, data["goal"], data["summary"],
             json.dumps(data["constraints"], ensure_ascii=False), json.dumps(data["decisions"], ensure_ascii=False),
             json.dumps(data["completed"], ensure_ascii=False), json.dumps(data["in_progress"], ensure_ascii=False),
             json.dumps(data["blocked"], ensure_ascii=False), json.dumps(data["open_questions"], ensure_ascii=False),
             json.dumps(data["artifacts"], ensure_ascii=False), json.dumps(data["next_actions"], ensure_ascii=False),
             data["covered_until_message_id"], data["version"], data["updated_at"]),
        )
    return data


def record_summary(conversation_id, level, range_start_id, range_end_id, summary,
                   source_message_ids=None, parent_summary_id=None):
    now = _now()
    try:
        ids = list(source_message_ids or [])
    except Exception:
        ids = []
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT OR IGNORE INTO conversation_summaries(conversation_id, level, range_start_id, "
            "range_end_id, summary, source_message_ids, parent_summary_id, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (int(conversation_id), int(level), range_start_id, range_end_id, str(summary or ""),
             json.dumps(ids, ensure_ascii=False), parent_summary_id, now),
        )
    return True


def list_summaries(conversation_id, level=None, limit=20):
    sql = "SELECT * FROM conversation_summaries WHERE conversation_id=?"
    args = [int(conversation_id)]
    if level is not None:
        sql += " AND level=?"
        args.append(int(level))
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(max(1, min(int(limit), 100)))
    with db_cursor() as cur:
        rows = []
        for r in cur.execute(sql, args).fetchall():
            d = dict(r)
            d["source_message_ids"] = _loads(d.get("source_message_ids"), [])
            rows.append(d)
        return rows


def rollup_level1(conversation_id, batch=5):
    rows = list_summaries(conversation_id, level=1, limit=batch)
    if len(rows) < batch:
        return None
    rows = list(reversed(rows))
    start = rows[0].get("range_start_id")
    end = rows[-1].get("range_end_id")
    with db_cursor() as cur:
        existing = cur.execute(
            "SELECT id FROM conversation_summaries WHERE conversation_id=? AND level=2 AND "
            "range_start_id=? AND range_end_id=?", (int(conversation_id), start, end),
        ).fetchone()
    if existing:
        return None
    summary = "【阶段摘要】\n" + "\n\n".join(
        "章节 %s-%s: %s" % (r.get("range_start_id"), r.get("range_end_id"), str(r.get("summary") or "")[:1500])
        for r in rows
    )
    source = []
    for r in rows:
        source.extend(r.get("source_message_ids") or [])
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO conversation_summaries(conversation_id, level, range_start_id, range_end_id, "
            "summary, source_message_ids, parent_summary_id, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (int(conversation_id), 2, start, end, summary[:8000],
             json.dumps(source[-500:], ensure_ascii=False), rows[-1].get("id"), _now()),
        )
        return cur.lastrowid
