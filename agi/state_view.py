"""Read-only state snapshot for the main-AGI operator."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

from . import agents, approvals, backlog, heartbeat, incidents


def snapshot(conn: sqlite3.Connection) -> dict:
    agents.ensure_schema(conn)
    incidents.ensure_schema(conn)
    backlog.ensure_schema(conn)
    approvals.ensure_schema(conn)
    agent_counts = dict(conn.execute("SELECT status,COUNT(*) FROM agi_agents GROUP BY status").fetchall())
    incident_counts = dict(conn.execute("SELECT status,COUNT(*) FROM agi_incidents GROUP BY status").fetchall())
    backlog_counts = dict(conn.execute("SELECT status,COUNT(*) FROM agi_backlog GROUP BY status").fetchall())
    top = backlog.list_ready(conn, 5)
    return {
        "health": "ok",
        "version": _version(),
        "services": {
            "agi": "active",
            "supervisor": _service("supervisor"),
            "scheduler": _service("scheduler"),
            "local": _local_service(conn),
        },
        "agents": agent_counts,
        "incidents": incident_counts,
        "backlog": backlog_counts,
        "pending_approvals": [
            {"id": a["id"], "tool": a["tool"], "description": a.get("description") or ""}
            for a in approvals.list_pending(conn, 5)
        ],
        "blocked_backlog": [
            {"id": t["id"], "goal": t["goal"], "reason": t.get("blocked_reason")}
            for t in backlog.list_status(conn, "blocked", 10)
        ],
        "top_backlog": [
            {"id": t["id"], "goal": t["goal"], "score": backlog.score(t),
             "requires_account": bool(t.get("requires_account")),
             "requires_approval": bool(t.get("requires_approval"))}
            for t in top
        ],
    }


def _version() -> str:
    path = Path(os.environ.get("SASES_VERSION_FILE", "data/version.txt"))
    try:
        if path.is_file():
            return path.read_text(encoding="utf-8").strip() or "unknown"
    except Exception:
        pass
    return os.environ.get("SASES_VERSION", "unknown")


def _local_service(conn: sqlite3.Connection) -> str:
    try:
        row = conn.execute("SELECT last_seen FROM agi_local_heartbeat WHERE node_id='local'").fetchone()
        if not row:
            return "unknown"
        age = max(0, int(time.time()) - int(row[0]))
        return "active" if age < 30 else f"stale({age}s)"
    except Exception:
        return "unknown"


def _service(name: str) -> str:
    age = heartbeat.age(name)
    if age is None:
        return "unknown"
    return "active" if age < 30 else f"stale({int(age)}s)"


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
    blocked = state.get("blocked_backlog") or []
    if blocked:
        lines += ["", "## 阻塞", ""]
        for item in blocked:
            lines.append(f"- #{item.get('id')} {item.get('goal')} ({item.get('reason')})")
    pending = state.get("pending_approvals") or []
    if pending:
        lines += ["", "## 待你处理", ""]
        for a in pending:
            lines.append(f"- approval #{a.get('id')} {a.get('description') or a.get('tool')}")
    if top:
        lines += ["", "## 优先级", ""]
        for item in top:
            lines.append(f"- P{item.get('score')}: #{item.get('id')} {item.get('goal')}")
    return "\n".join(lines)
