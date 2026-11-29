"""Core read-only HTTP handlers (observability)."""
from __future__ import annotations

import sqlite3

from . import agents, agent_trace, incidents, observability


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
    if path == "/observability/loops":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            handler._send(200, observability.loop_report(conn))
        finally:
            conn.close()
        return True
    return False
