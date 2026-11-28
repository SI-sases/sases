"""Stable hashes for agent observability (no execution decisions)."""
from __future__ import annotations

import hashlib
import json


def _hash(value) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def action_hash(tool: str, args: dict | None) -> str:
    return _hash({"tool": tool, "args": args or {}})


def state_hash(result: dict | None) -> str:
    result = result or {}
    return _hash({
        "url": result.get("url"),
        "title": result.get("title"),
        "text": str(result.get("text") or "")[-2000:],
        "elements": result.get("elements") or [],
    })


def progress_hash(step: int, result: dict | None) -> str:
    result = result or {}
    return _hash({
        "step": step,
        "path": result.get("path"),
        "url": result.get("url"),
        "ok": result.get("ok"),
        "bytes": result.get("bytes"),
    })


def analyze_trace(rows: list[dict], action_limit: int = 3,
                  state_limit: int = 4, progress_limit: int = 10) -> dict:
    """Return loop signals for the main AGI. Never executes anything."""
    actions = []
    states = []
    progress = []
    for row in rows:
        actions.append(str(row.get("action_hash") or ""))
        states.append(str(row.get("state_hash") or ""))
        progress.append(str(row.get("progress_hash") or ""))
    signals = []
    if _streak(actions) >= action_limit:
        signals.append({"type": "action_repeat", "streak": _streak(actions)})
    if _streak(states) >= state_limit:
        signals.append({"type": "state_stall", "streak": _streak(states)})
    if _streak(progress) >= progress_limit:
        signals.append({"type": "no_progress", "streak": _streak(progress)})
    if len(actions) >= 4 and actions[-1] == actions[-3] and actions[-2] == actions[-4]:
        signals.append({"type": "oscillation"})
    return {"loop_suspected": bool(signals), "signals": signals,
            "steps": len(rows)}


def _streak(values: list[str]) -> int:
    if not values:
        return 0
    best = 1
    current = 1
    for a, b in zip(values, values[1:]):
        current = current + 1 if a and a == b else 1
        best = max(best, current)
    return best


def summary(conn) -> dict:
    """Read-only counts for the main AGI dashboard."""
    from . import agents, incidents
    incidents.ensure_schema(conn)
    agents.ensure_schema(conn)
    incident_counts = dict(conn.execute(
        "SELECT status, COUNT(*) FROM agi_incidents GROUP BY status").fetchall())
    failure_counts = dict(conn.execute(
        "SELECT failure_type, COUNT(*) FROM agi_incidents GROUP BY failure_type").fetchall())
    agent_counts = dict(conn.execute(
        "SELECT status, COUNT(*) FROM agi_agents GROUP BY status").fetchall())
    return {"ok": True, "incidents": incident_counts, "failures": failure_counts,
            "agents": agent_counts}


def loop_report(conn) -> dict:
    """Read-only loop signals for active/queued agents."""
    from . import agent_trace, agents
    agents.ensure_schema(conn)
    rows = []
    for agent in agents.list_agents(conn):
        if agent.get("status") not in {"active", "queued"}:
            continue
        trace = agent_trace.list_for(conn, str(agent.get("agent_id") or ""))
        signals = analyze_trace(trace)
        if signals["loop_suspected"]:
            rows.append({"agent_id": agent.get("agent_id"),
                         "status": agent.get("status"),
                         "goal": agent.get("goal"),
                         "signals": signals})
    return {"ok": True, "agents": rows, "count": len(rows)}


def agent_dashboard(conn) -> dict:
    """Read-only dashboard rows for main-AGI supervision."""
    from . import agent_trace, agents, incidents
    agents.ensure_schema(conn)
    incidents.ensure_schema(conn)
    rows = []
    for agent in agents.list_agents(conn):
        aid = str(agent.get("agent_id") or "")
        trace = agent_trace.list_for(conn, aid)
        signals = analyze_trace(trace)
        inc = incidents.list_for_agent(conn, aid, 1)
        rows.append({"agent_id": aid, "status": agent.get("status"),
                     "goal": agent.get("goal"), "progress": agent.get("progress"),
                     "last_seen": agent.get("last_seen"),
                     "signals": signals,
                     "incident": inc[0] if inc else None})
    return {"ok": True, "agents": rows, "count": len(rows)}
