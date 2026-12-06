"""Core read-only HTTP handlers (observability)."""
from __future__ import annotations

import sqlite3

from . import agents, agent_trace, context_builder, context_pack, incidents, observability


def handle_get(handler, path: str) -> bool:
    if path == "/observability":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            handler._send(200, observability.summary(conn))
        finally:
            conn.close()
        return True
    if path == "/observability/agents":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            handler._send(200, observability.agent_dashboard(conn))
        finally:
            conn.close()
        return True
    if path.startswith("/agents"):
        conn = sqlite3.connect(handler.agi.db_path)
        conn.row_factory = sqlite3.Row
        try:
            parts = [p for p in path.split("?")[0].split("/") if p]
            if len(parts) >= 2 and not path.startswith("/agents?"):
                agent_id = parts[1]
                agent = agents.get_agent(conn, agent_id)
                if not agent:
                    handler._send(404, {"error": "agent not found"})
                    return True
                if len(parts) >= 3 and parts[2] == "trace":
                    handler._send(200, {"trace": agent_trace.list_for(conn, agent_id)})
                elif len(parts) >= 3 and parts[2] == "signals":
                    rows = agent_trace.list_for(conn, agent_id)
                    handler._send(200, {"signals": observability.analyze_trace(rows)})
                elif len(parts) >= 3 and parts[2] == "timeline":
                    rows = agent_trace.list_for(conn, agent_id)
                    handler._send(200, {"agent": agent, "trace": rows,
                                        "signals": observability.analyze_trace(rows),
                                        "incidents": incidents.list_for_agent(conn, agent_id)})
                elif len(parts) >= 3 and parts[2] == "messages":
                    handler._send(200, {"messages": agents.messages(conn, agent_id)})
                elif len(parts) >= 3 and parts[2] == "wait":
                    from urllib.parse import parse_qs, urlparse
                    import time
                    timeout = min(60.0, max(0.0, float(parse_qs(urlparse(path).query).get("timeout", ["20"])[0])))
                    deadline = time.time() + timeout
                    while agent.get("status") in ("queued", "active", "needs_approval") and time.time() < deadline:
                        time.sleep(0.25)
                        agent = agents.get_agent(conn, agent_id) or agent
                    handler._send(200, {"agent": agent,
                                        "timed_out": agent.get("status") in ("queued", "active", "needs_approval")})
                elif len(parts) >= 3 and parts[2] == "result":
                    import json
                    handler._send(200, {"agent_id": agent_id, "status": agent.get("status"),
                                        "result": json.loads(agent.get("result_json") or "null")})
                else:
                    handler._send(200, {"agent": agent})
                return True
            data = agents.list_agents(conn)
            handler._send(200, {"agents": data,
                                "active": sum(1 for a in data if a.get("status") == "active")})
        finally:
            conn.close()
        return True
    if path.startswith("/incidents"):
        from urllib.parse import parse_qs, urlparse
        parts = [p for p in path.split("?")[0].split("/") if p]
        query = parse_qs(urlparse(path).query)
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            if len(parts) >= 2:
                row = incidents.get(conn, int(parts[1]))
                handler._send(200 if row else 404, {"incident": row})
            elif query.get("status", ["open"])[0] == "all":
                handler._send(200, {"incidents": incidents.list_all(conn)})
            elif query.get("status", ["open"])[0] != "open":
                handler._send(200, {"incidents": incidents.list_by_status(conn, query["status"][0])})
            else:
                handler._send(200, {"incidents": incidents.list_open(conn)})
        finally:
            conn.close()
        return True
    if path.startswith("/context/by-conversation"):
        from urllib.parse import parse_qs, urlparse
        conversation_id = int(parse_qs(urlparse(path).query).get("conversation_id", ["0"])[0])
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            pack = context_pack.find_by_conversation(conn, conversation_id)
            handler._send(200, {"context": pack} if pack else {"context": None})
        finally:
            conn.close()
        return True
    if path.startswith("/context/"):
        parts = [p for p in path.split("?")[0].split("/") if p]
        ctx_id = parts[1] if len(parts) > 1 else ""
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            if len(parts) > 2 and parts[2] == "render":
                handler._send(200, context_pack.render(conn, ctx_id))
            else:
                pack = context_pack.get(conn, ctx_id)
                handler._send(200 if pack else 404,
                              {"context": pack} if pack else {"error": "context not found"})
        finally:
            conn.close()
        return True
    if path == "/observability/loops":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            handler._send(200, observability.loop_report(conn))
        finally:
            conn.close()
        return True
    return False


def handle_post(handler, path: str, body: dict) -> bool:
    if path == "/incidents":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            incident_id = incidents.create(
                conn, str(body.get("agent_id") or ""), str(body.get("node_id") or "local"),
                str(body.get("goal") or ""), str(body.get("error") or ""),
                str(body.get("trace_id") or ""), body.get("signal") or {})
            handler._send(200, {"ok": True, "incident_id": incident_id})
        finally:
            conn.close()
        return True
    if path == "/context/build":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            built = context_builder.build(
                conn, str(body.get("goal") or ""),
                conversation_id=body.get("conversation_id"),
                facts=body.get("facts") or [],
                artifacts=body.get("artifacts") or [],
                constraints=body.get("constraints") or [],
                acceptance=body.get("acceptance") or [],
                history_summary=str(body.get("history_summary") or ""),
                parent_context_id=str(body.get("parent_context_id") or ""),
                budget=int(body.get("budget") or 4000),
            )
            handler._send(200, built)
        finally:
            conn.close()
        return True
    return False
