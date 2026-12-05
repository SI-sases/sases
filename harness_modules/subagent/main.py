import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def run(params):
    goal = str((params or {}).get("goal") or "").strip()
    if not goal:
        return {"success": False, "error": "goal 不能为空"}
    from core.services.run_context import get_current
    from core.services.capacity_service import acquire_subagent_slot, release_subagent_slot
    ctx = get_current()
    agent_id = str((params or {}).get("agent_id") or "").strip() or str(ctx.get("subagent_agent_id") or "").strip() or None
    if not ctx.get("user_id") or not ctx.get("conversation_id"):
        return {"success": False, "error": "缺少父 run 上下文"}
    if not acquire_subagent_slot(30):
        return {"success": False, "error": "子智能体并发已满，请稍后继续"}
    try:
        from core.db import db_cursor
        from core.services import agent_loop
        with db_cursor(commit=True) as cur:
            cur.execute("INSERT INTO conversations (user_id,title,hidden,is_subagent) VALUES (?,?,1,1)",
                        (ctx["user_id"], "子任务"))
            cid = cur.lastrowid
            parent_id = ctx.get("run_id")
            cur.execute("INSERT INTO supervisor_runs (user_id,conversation_id,supervisor_id,goal,status,"
                        "current_round,max_rounds,history,task_type,parent_run_id,root_run_id,role,depth) "
                        "VALUES (?,?,?,?,'running',0,1,'[]','subagent',?,?, 'child', 0)",
                        (ctx["user_id"], cid, "sases_assistant", goal, parent_id, parent_id))
            rid = cur.lastrowid
            cur.execute("INSERT INTO messages (conversation_id, sender, content, msg_type) VALUES (?, 'user', ?, 'standard')",
                        (cid, goal))
        loop = asyncio.run(agent_loop.run(
            ctx["user_id"], cid, goal, max_steps=min(int((params or {}).get("max_steps") or 4), 6),
            run_id=rid, mode="fast",
            allowed_tool_ids=["file_read", "grep_code", "dir_tree"],
            agent_id=agent_id,
        ))
        with db_cursor(commit=True) as cur:
            import json as _json_res
            _content_res = str(loop.get("content") or "").strip()
            cur.execute("UPDATE supervisor_runs SET status=?, finished_at=datetime('now'), result=? WHERE id=?",
                        ("completed" if loop.get("status") == "ok" else "failed",
                         _json_res.dumps({"status": loop.get("status"), "summary": _content_res[:8000]}, ensure_ascii=False),
                         rid))
            _content = str(loop.get("content") or "").strip()
            if _content:
                cur.execute("INSERT INTO messages (conversation_id, sender, content, msg_type) VALUES (?, 'assistant', ?, 'standard')",
                            (cid, _content[:8000]))
        return {"success": loop.get("status") == "ok",
                "run_id": rid, "child_conversation_id": cid,
                "result": str(loop.get("content") or "")[:4000]}
    except Exception as e:
        return {"success": False, "error": str(e)}
    finally:
        release_subagent_slot()
