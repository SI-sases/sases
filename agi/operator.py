"""Deterministic main-AGI operator facade.

The operator reads state, reports priorities and hands work to the scheduler.
It never executes browser/platform actions itself.
"""
from __future__ import annotations

import os
import sqlite3
import threading

from . import approvals, backlog, intent, operator_events, operator_loop, operator_store, optimization, optimizer, persona, scheduler, state_view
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


def _steer_agent(agent_id: str, text: str = "请继续执行当前任务",
                 action: str = "retry") -> None:
    try:
        _call("POST", f"/agents/{agent_id}/messages",
              {"message": text, "action": action})
    except Exception:
        pass


def _wait_with_steer(agent_id: str) -> dict:
    waited = _wait_agent(agent_id)
    if waited.get("timed_out"):
        _steer_agent(agent_id, "重试当前失败步骤", "retry")
        waited = _wait_agent(agent_id)
        if waited.get("timed_out"):
            _steer_agent(agent_id, "停止当前任务", "cancel")
    return waited


def _run_until_blocked(max_rounds: int = 5, session_id: int = 0) -> list:
    spawned = []
    for _ in range(max(1, min(max_rounds, 20))):
        result = scheduler.run_once(_db())
        batch = result.get("spawned") or []
        agents = result.get("agents") or []
        if not batch:
            break
        spawned.extend(batch)
        if session_id:
            conn = sqlite3.connect(_db())
            try:
                operator_events.add(conn, session_id, "spawned",
                                    {"tasks": batch, "agents": agents})
            finally:
                conn.close()
        for agent_id in agents:
            _wait_with_steer(agent_id)
        if result.get("stopped") or result.get("budget_exhausted"):
            break
    conn = sqlite3.connect(_db())
    try:
        for task in backlog.list_status(conn, "running", 50):
            agent_id = str(task.get("agent_id") or "")
            if agent_id:
                _wait_with_steer(agent_id)
        scheduler.run_once(_db())
    finally:
        conn.close()
    return spawned


def chat(text: str, session_id: int = 0, user_id: int = 0,
         conversation_id: int = 0) -> dict:
    text = (text or "").strip()
    conn = sqlite3.connect(_db())
    try:
        sid = operator_store.get_or_create(conn, session_id, user_id)
        history = operator_store.messages(conn, sid, 8)
        operator_store.message(conn, sid, "user", text)
        command = text.strip().lower()
        if command in {"/fish", "/work", "/brief"}:
            mode = (persona.set_conversation_mode(conn, conversation_id, command[1:])
                    if conversation_id else persona.set_mode(conn, user_id, command[1:]))
            md = {"fish": "🐟 收到，切到大肥鱼模式",
                  "work": "已切换到工作模式",
                  "brief": "已切换到简洁模式"}[mode]
            operator_store.message(conn, sid, "assistant", md)
            return {"ok": True, "session_id": sid, "intent": "mode",
                    "markdown": md, "mode": mode, "history": history}
        state = state_view.snapshot(conn)
        mode = persona.get_conversation_mode(conn, conversation_id, user_id)
        if text.strip().lower() in {"继续", "执行", "下一个", "开始", "跑", "go", "continue"}:
            kind = "execute"
        else:
            kind = intent.classify_llm(text, history)
        if kind == "optimize":
            result = optimizer.analyze(conn)
            lines = ["## 优化建议", ""]
            if not result.get("suggestions"):
                lines.append("当前没有明确优化建议。")
            for item in result.get("suggestions") or []:
                lines.append(f"- {item.get('failure_type')}: {item.get('suggestion')}")
            created = optimization.enqueue(conn)
            pending = approvals.list_pending(conn, 10)
            if created:
                lines += ["", "## 已安排", "", f"生成 {len(created)} 个待审批优化任务"]
            if pending:
                lines += ["", "## 待你处理", ""]
                for a in pending:
                    lines.append(f"- approval #{a['id']} {a.get('description') or a.get('tool')}")
            md = "\n".join(lines)
            operator_events.add(conn, sid, "optimization", result)
        elif kind == "status":
            md = state_view.markdown(state)
        elif kind == "execute":
            key = {"intent": "execute", "task": text.strip().lower(),
                   "done": int((state.get("agents") or {}).get("done", 0)),
                   "backlog_done": int((state.get("backlog") or {}).get("done", 0)),
                   "resolved": int((state.get("incidents") or {}).get("resolved", 0))}
            count, looped = operator_loop.observe(conn, sid, key)
            if looped:
                kind = "loop"
                md = state_view.markdown(state)
                md += ("\n\n## 循环检测\n\n"
                       f"同一状态已重复执行 {count} 次，未产生进展。已停止重复执行。\n"
                       "请处理 pending approval、blocked 或提供新任务。")
                operator_events.add(conn, sid, "loop_detected", {"count": count})
            else:
                threading.Thread(target=_run_until_blocked, args=(5, sid), daemon=True).start()
                md = state_view.markdown(state)
                md += "\n\n## 已执行\n\n后台执行中"
        else:
            md = state_view.markdown(state) + "\n\n" + _plan_markdown(conn)
            kind = "plan"
        md = persona.render(state, md, mode)
        operator_store.message(conn, sid, "assistant", md)
        return {"ok": True, "session_id": sid, "intent": kind, "markdown": md,
                "state": state, "history": history, "mode": mode}
    finally:
        conn.close()
