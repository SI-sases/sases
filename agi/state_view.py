"""Read-only state snapshot for the main-AGI operator."""
from __future__ import annotations

import json
import os
import sqlite3

from . import agents, backlog, incidents


def snapshot(conn: sqlite3.Connection) -> dict:
    agents.ensure_schema(conn)
    incidents.ensure_schema(conn)
    backlog.ensure_schema(conn)
    agent_counts = dict(conn.execute("SELECT status,COUNT(*) FROM agi_agents GROUP BY status").fetchall())
    incident_counts = dict(conn.execute("SELECT status,COUNT(*) FROM agi_incidents GROUP BY status").fetchall())
    backlog_counts = dict(conn.execute("SELECT status,COUNT(*) FROM agi_backlog GROUP BY status").fetchall())
    top = backlog.list_ready(conn, 5)
    return {
        "health": "ok",
        "version": os.environ.get("SASES_VERSION", "hq57"),
        "services": {
            "agi": "active",
            "supervisor": "active",
            "scheduler": "active",
            "local": os.environ.get("SASES_LOCAL_STATUS", "running"),
        },
        "agents": agent_counts,
        "incidents": incident_counts,
        "backlog": backlog_counts,
        "top_backlog": [
            {"id": t["id"], "goal": t["goal"], "score": backlog.score(t),
             "requires_account": bool(t.get("requires_account")),
             "requires_approval": bool(t.get("requires_approval"))}
            for t in top
        ],
    }


def markdown(state: dict) -> str:
    def counts(name: str) -> str:
        data = state.get(name) or {}
        return ", ".join(f"{k}={v}" for k, v in sorted(data.items())) or "空"

    lines = [
        "## 现状",
        "",
        f"version: `{state.get('version')}`",
        f"agents: {counts('agents')}",
        f"incidents: {counts('incidents')}",
        f"backlog: {counts('backlog')}",
    ]
    top = state.get("top_backlog") or []
    if top:
        lines += ["", "## 优先级", ""]
        for item in top:
            lines.append(f"- P{item.get('score')}: #{item.get('id')} {item.get('goal')}")
    return "\n".join(lines)
