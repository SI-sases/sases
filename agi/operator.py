"""Deterministic main-AGI operator facade.

The operator reads state, reports priorities and hands work to the scheduler.
It never executes browser/platform actions itself.
"""
from __future__ import annotations

import os
import sqlite3

from . import backlog, intent, operator_store, scheduler, state_view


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


def _run_until_blocked(max_rounds: int = 5) -> list:
    spawned = []
    for _ in range(max(1, min(max_rounds, 20))):
        result = scheduler.run_once(_db())
        batch = result.get("spawned") or []
        if not batch:
            break
        spawned.extend(batch)
        if result.get("stopped") or result.get("budget_exhausted"):
            break
    return spawned


def chat(text: str, session_id: int = 0, user_id: int = 0) -> dict:
    text = (text or "").strip()
    conn = sqlite3.connect(_db())
    try:
        sid = operator_store.get_or_create(conn, session_id, user_id)
        operator_store.message(conn, sid, "user", text)
        state = state_view.snapshot(conn)
        kind = intent.classify(text)
        if kind == "status":
            md = state_view.markdown(state)
        elif kind == "execute":
            spawned = _run_until_blocked()
            md = state_view.markdown(state_view.snapshot(conn))
            md += "\n\n## 已执行\n\n" + f"spawned={spawned}"
        else:
            md = state_view.markdown(state) + "\n\n" + _plan_markdown(conn)
            kind = "plan"
        operator_store.message(conn, sid, "assistant", md)
        return {"ok": True, "session_id": sid, "intent": kind, "markdown": md,
                "state": state}
    finally:
        conn.close()
