"""Deterministic main-AGI operator facade.

The operator reads state, reports priorities and hands work to the scheduler.
It never executes browser/platform actions itself.
"""
from __future__ import annotations

import os
import sqlite3

from . import backlog, operator_store, scheduler, state_view


def _db() -> str:
    return os.environ.get("SASES_AGI_DB", "data/agi.db")


def _plan_markdown(conn: sqlite3.Connection) -> str:
    rows = backlog.list_ready(conn, 10)
    lines = ["## 优先级", ""]
    if not rows:
        lines.append("backlog 为空")
    for task in rows:
        lines.append(f"- P{backlog.score(task)} #{task['id']} {task['goal']}")
    return "\n".join(lines)


def chat(text: str, session_id: int = 0, user_id: int = 0) -> dict:
    text = (text or "").strip()
    conn = sqlite3.connect(_db())
    try:
        sid = operator_store.get_or_create(conn, session_id, user_id)
        operator_store.message(conn, sid, "user", text)
        state = state_view.snapshot(conn)
        low = text.lower()
        if any(word in text for word in ("状态", "到哪", "现在", "现状")) and not any(
                word in text for word in ("执行", "继续", "根据建议")):
            md = state_view.markdown(state)
            kind = "status"
        elif any(word in text for word in ("执行", "继续", "根据建议", "优先级执行")):
            result = scheduler.run_once(_db())
            md = state_view.markdown(state_view.snapshot(conn))
            md += "\n\n## 已执行\n\n" + f"spawned={result.get('spawned') or []}"
            kind = "execute"
        else:
            md = state_view.markdown(state) + "\n\n" + _plan_markdown(conn)
            kind = "plan"
        operator_store.message(conn, sid, "assistant", md)
        return {"ok": True, "session_id": sid, "intent": kind, "markdown": md,
                "state": state}
    finally:
        conn.close()
