"""POST /agents/* action routes."""
from __future__ import annotations

import sqlite3

from . import agents, context_pack, node_health
from .executor import execute
from .package import TaskPackage


def handle_post(handler, path: str, body: dict) -> bool:
    if not path.startswith("/agents/"):
        return False
    action = path.rsplit("/", 1)[-1]
    conn = sqlite3.connect(handler.agi.db_path)
    conn.row_factory = sqlite3.Row
    try:
        parts = [p for p in path.split("?")[0].split("/") if p]
        if len(parts) >= 3 and parts[2] == "trace":
            from . import agent_trace
            agent_trace.add(conn, parts[1], int(body.get("seq") or 0),
                            str(body.get("event_type") or "tool"),
                            str(body.get("tool") or ""),
                            body.get("args") or {}, body.get("result") or {},
                            str(body.get("action_hash") or ""),
                            str(body.get("state_hash") or ""),
                            str(body.get("progress_hash") or ""))
            handler._send(200, {"ok": True})
            return
        if len(parts) >= 3 and parts[2] in {"message", "cancel", "claim", "progress", "finish", "requeue"}:
            agent_id = parts[1]
            if not agents.get_agent(conn, agent_id):
                handler._send(404, {"error": "agent not found"})
                return
            if parts[2] == "cancel":
                ok = agents.cancel(conn, agent_id)
                handler._send(200 if ok else 409, {"ok": ok})
                return
            if parts[2] == "requeue":
                ok = agents.requeue(conn, agent_id)
                handler._send(200 if ok else 409, {"ok": ok})
                return
            if parts[2] == "claim":
                ok = agents.claim_agent(conn, agent_id, str(body.get("owner") or "local"),
                                        int(body.get("ttl") or 300))
                handler._send(200 if ok else 409, {"ok": ok})
                return
            if parts[2] == "progress":
                ok = agents.set_progress(conn, agent_id, str(body.get("progress") or ""))
                handler._send(200 if ok else 404, {"ok": ok})
                return
            if parts[2] == "finish":
                ok = agents.finish(conn, agent_id, str(body.get("status") or "done"),
                                   body.get("result"))
                handler._send(200 if ok else 404, {"ok": ok})
                return
            text = str(body.get("message") or "").strip()
            if not text:
                handler._send(400, {"error": "message is required"})
                return
            msg_id = agents.add_message(conn, agent_id, "parent_to_child", "steer",
                                       {"message": text,
                                        "action": str(body.get("action") or "")})
            handler._send(200, {"ok": True, "message_id": msg_id})
            return
        if action == "fork":
            from . import context_pack
            cid = str(body.get("context_id") or "")
            goal = str(body.get("goal") or "forked task")
            child_ctx = context_pack.fork(conn, cid, goal)
            if not child_ctx:
                handler._send(404, {"error": "context not found"})
                return
            agent_id = agents.spawn(
                conn, str(body.get("node_id") or "local"),
                {"goal": goal}, "sub", "", int(body.get("ttl") or 600),
                name=str(body.get("name") or goal[:32]), goal=goal,
                kind="subagent", status="queued",
                context={"context_id": child_ctx, "source": "fork"},
                parent_agent_id=str(body.get("parent_agent_id") or ""),
                depth=int(body.get("depth") or 1),
            )
            handler._send(200, {"ok": True, "agent_id": agent_id,
                             "context_id": child_ctx})
            return
        if action == "execute":
            from .executor import execute
            from .package import TaskPackage
            package = TaskPackage(**body.get("package", {}))
            agent_id = str(body.get("agent_id") or "")
            if agent_id:
                agents.lease(conn, agent_id, str(body.get("owner") or "main"), int(body.get("ttl") or 60))
            result = execute(package, handler.agi.registry, conn,
                             owner=str(body.get("owner") or "main"),
                             profile=str(body.get("profile") or "sub"))
            if agent_id:
                agents.finish(conn, agent_id, "done" if result.get("ok") else "failed")
            handler._send(200, result)
            return
        if action == "spawn":
            node_id = str(body.get("node_id") or "local")
            if node_id in {"local", "desktop"} and not node_health.local_online(conn):
                handler._send(409, {"ok": False, "error": "local_offline"})
                return
            agent_id = agents.spawn(
                conn, str(body.get("node_id") or "local"),
                body.get("task") or {}, str(body.get("role") or "sub"),
                str(body.get("parent_run_id") or ""), int(body.get("ttl") or 300),
                str(body.get("name") or ""), str(body.get("goal") or ""),
                str(body.get("kind") or "subagent"), str(body.get("trace_id") or ""),
                str(body.get("status") or "active"),
                body.get("context") or {}, str(body.get("model_profile") or ""),
                body.get("result_schema") or {}, str(body.get("parent_agent_id") or ""),
                int(body.get("depth") or 0),
            )
            handler._send(200, {"ok": True, "agent_id": agent_id})
            return
        agent_id = str(body.get("agent_id") or "")
        if action == "lease":
            ok = agents.lease(conn, agent_id, str(body.get("owner") or "main"),
                              int(body.get("ttl") or 60))
        elif action == "heartbeat":
            ok = agents.heartbeat(conn, agent_id, str(body.get("owner") or "main"),
                                  int(body.get("ttl") or 60))
        elif action == "finish":
            ok = agents.finish(conn, agent_id, str(body.get("status") or "done"))
        else:
            handler._send(404, {"error": "not found"})
            return
        handler._send(200 if ok else 409, {"ok": ok})
        return
    finally:
        conn.close()
    return True
