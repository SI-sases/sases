"""Deterministic main-AGI operator facade.

The operator reads state, reports priorities and hands work to the scheduler.
It never executes browser/platform actions itself.
"""
from __future__ import annotations

import os
import sqlite3
import threading

from . import backlog, intent, operator_store, scheduler, state_view
from .local_bridge import _call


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


def _wait_agent(agent_id: str, timeout: int = 30) -> dict:
    try:
        return _call("GET", f"/agents/{agent_id}/wait?timeout={max(1, min(timeout, 60))}")
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def _steer_agent(agent_id: str, text: str = "请继续执行当前任务") -> None:
    try:
        _call("POST", f"/agents/{agent_id}/messages",
              {"message": text})
    except Exception:
        pass


def _run_until_blocked(max_rounds: int = 5) -> list:
    spawned = []
    for _ in range(max(1, min(max_rounds, 20))):
        result = scheduler.run_once(_db())
        batch = result.get("spawned") or []
        agents = result.get("agents") or []
        if not batch:
            break
        spawned.extend(batch)
        for agent_id in agents:
            waited = _wait_agent(agent_id)
            if waited.get("timed_out"):
                _steer_agent(agent_id)
        if result.get("stopped") or result.get("budget_exhausted"):
            break
    conn = sqlite3.connect(_db())
    try:
        for task in backlog.list_status(conn, "running", 50):
            agent_id = str(task.get("agent_id") or "")
            if agent_id:
                _wait_agent(agent_id)
        scheduler.run_once(_db())
    finally:
        conn.close()
    return spawned


def chat(text: str, session_id: int = 0, user_id: int = 0) -> dict:
    text = (text or "").strip()
    conn = sqlite3.connect(_db())
    try:
        sid = operator_store.get_or_create(conn, session_id, user_id)
        history = operator_store.messages(conn, sid, 8)
        operator_store.message(conn, sid, "user", text)
        state = state_view.snapshot(conn)
        kind = intent.classify_llm(text, history)
        if kind == "status":
            md = state_view.markdown(state)
        elif kind == "execute":
            threading.Thread(target=_run_until_blocked, daemon=True).start()
            md = state_view.markdown(state)
            md += "\n\n## 已执行\n\n后台执行中"
        else:
            md = state_view.markdown(state) + "\n\n" + _plan_markdown(conn)
            kind = "plan"
        operator_store.message(conn, sid, "assistant", md)
        return {"ok": True, "session_id": sid, "intent": kind, "markdown": md,
                "state": state, "history": history}
    finally:
        conn.close()
