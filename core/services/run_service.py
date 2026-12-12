# core/services/run_service.py
# -*- coding: utf-8 -*-
"""统一运行入口：一个 run → 一个 agent_loop。"""
import os

from ..db import db_cursor


def create_run(user_id, conversation_id, source, goal, supervisor_id="sases_assistant", max_rounds=10, budget_tokens=0, timeout_seconds=0, file_scope=None):
    from . import supervisor_service
    run_id = supervisor_service.create_run(
        int(user_id), int(conversation_id), supervisor_id or "sases_assistant",
        str(goal), task_type=str(source or "chat"), max_rounds=int(max_rounds))
    if budget_tokens or timeout_seconds:
        try:
            with db_cursor(commit=True) as cur:
                if budget_tokens:
                    cur.execute("UPDATE supervisor_runs SET budget_tokens=? WHERE id=?",
                                (int(budget_tokens), int(run_id)))
                if timeout_seconds:
                    cur.execute("UPDATE supervisor_runs SET deadline_at=datetime('now', ?) WHERE id=?",
                                ("+" + str(int(timeout_seconds)) + " seconds", int(run_id)))
                if file_scope:
                    import json as _json
                    cur.execute("UPDATE supervisor_runs SET file_scope=? WHERE id=?",
                                (_json.dumps(list(file_scope), ensure_ascii=False), int(run_id)))
        except Exception:
            pass
    return run_id


def recover_stale_runs():
    """断网/重启恢复：running 但 heartbeat 过期的 run 标记 interrupted。"""
    try:
        with db_cursor(commit=True) as cur:
            cur.execute(
                "UPDATE supervisor_runs SET status='interrupted', finished_at=datetime('now') "
                "WHERE status='running'")
            n = cur.rowcount
        if n:
            print("[run] recovered stale runs: " + str(n))
        return n
    except Exception as e:
        print("[run] recover stale failed: " + str(e))
        return 0


async def run_once(user_id, conversation_id, goal, source="chat",
                   supervisor_id="sases_assistant", max_steps=8, skill_ids=None,
                   run_id=None, finish=True, allowed_tool_ids=None,
                   resume=False, on_event=None, permissions=None, agent_id=None,
                   subagent_agent_id=None, multi_agent=False, budget_tokens=0, timeout_seconds=0,
                   on_token=None, mcp_ids=None):
    from .agent_loop import run
    from . import execution_gateway
    rid = run_id or create_run(user_id, conversation_id, source, goal, supervisor_id,
                               budget_tokens=budget_tokens, timeout_seconds=timeout_seconds)
    try:
        r = await run(int(user_id), int(conversation_id), str(goal),
                      allowed_tool_ids=allowed_tool_ids,
                      max_steps=int(max_steps), run_id=int(rid), mode="strict",
                      supervisor_id=supervisor_id, skill_ids=skill_ids,
                      resume=resume, on_event=on_event, permissions=permissions, agent_id=agent_id,
                      subagent_agent_id=subagent_agent_id, multi_agent=multi_agent,
                      budget_tokens=budget_tokens, on_token=on_token, mcp_ids=mcp_ids)
        # Output gate: never let a main run claim a final "cannot" after a
        # single attempt.  A failed/blocked status needs at least two attempts,
        # two distinct paths, evidence, and an incident.
        try:
            from . import incident_service
            _text = str(r.get("content") or "")
            _failure_words = ("无法", "不能", "失败", "不行", "做不了", "blocked", "failed")
            if any(w in _text for w in _failure_words) and not incident_service.can_report_blocked(rid):
                r = dict(r)
                r["status"] = "partial"
                r["content"] = ("任务尚未达到最终失败条件；已记录本次尝试。"
                                "继续重试或切换路径后再向用户反馈。")
        except Exception as _gate_exc:
            print("[gate] output check failed: " + str(_gate_exc))
        status = str(r.get("status") or "")
        mapped = "completed" if status == "ok" else (
            "failed" if status in ("max_steps", "verification_failed", "plan_incomplete",
                                   "plan_required", "error", "budget_exceeded") else status)
        if mapped in ("completed", "failed", "partial") and finish:
            try:
                execution_gateway._finish(int(rid), int(conversation_id), supervisor_id,
                                          mapped, r.get("content") or "", source)
            except Exception as e:
                print("[run] finish 失败: " + str(e))
        return {"run_id": rid, "status": mapped, "loop": r}
    except Exception as e:
        try:
            supervisor_service.finish_run(int(rid), "failed")
        except Exception:
            pass
        return {"run_id": rid, "status": "failed", "error": str(e)}
