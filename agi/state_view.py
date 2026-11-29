"""Read-only state snapshot for the main-AGI operator."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

from . import agents, approvals, backlog, escalation, heartbeat, incidents, notifications


def _rows(cursor):
    cols = [d[0] for d in cursor.description]
    out = []
    for row in cursor:
        if hasattr(row, "keys"):
            out.append({k: row[k] for k in row.keys()})
        else:
            out.append(dict(zip(cols, row)))
    return out


def snapshot(conn: sqlite3.Connection) -> dict:
    agents.ensure_schema(conn)
    incidents.ensure_schema(conn)
    backlog.ensure_schema(conn)
    approvals.ensure_schema(conn)
    escalation.ensure_schema(conn)
    notifications.ensure_schema(conn)
    agent_counts = {row[0]: row[1] for row in conn.execute("SELECT status,COUNT(*) FROM agi_agents GROUP BY status").fetchall()}
    incident_counts = {row[0]: row[1] for row in conn.execute("SELECT status,COUNT(*) FROM agi_incidents GROUP BY status").fetchall()}
    backlog_counts = {row[0]: row[1] for row in conn.execute("SELECT status,COUNT(*) FROM agi_backlog GROUP BY status").fetchall()}
    escalation_counts = {row[0]: row[1] for row in conn.execute("SELECT status,COUNT(*) FROM agi_escalations GROUP BY status").fetchall()}
    unread = conn.execute("SELECT COUNT(*) FROM agi_notifications WHERE read_at IS NULL").fetchone()[0]
    failed_agents = _rows(conn.execute(
        "SELECT agent_id,name,node_id,updated_at,substr(result_json,1,200) AS error "
        "FROM agi_agents WHERE status='failed' ORDER BY updated_at DESC LIMIT 5"))
    recent_escalations = escalation.list_open(conn, 5)
    failure_stats = _rows(conn.execute(
        "SELECT failure_type,COUNT(*) AS count FROM agi_incidents GROUP BY failure_type ORDER BY count DESC LIMIT 8"))
    node_failures = _rows(conn.execute(
        "SELECT node_id,COUNT(*) AS count FROM agi_agents WHERE status='failed' GROUP BY node_id"))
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
        "escalations": escalation_counts,
        "unread_notifications": int(unread),
        "failed_agents": failed_agents,
        "recent_escalations": recent_escalations,
        "failure_stats": failure_stats,
        "node_failures": node_failures,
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
        f"escalations: {counts('escalations')}",
        f"unread_notifications: {state.get('unread_notifications', 0)}",
        f"backlog: {counts('backlog')}",
    ]
    failed = state.get("failed_agents") or []
    if failed:
        lines += ["", "## 最近失败", ""]
        for item in failed:
            lines.append(f"- `{item.get('name')}` ({item.get('agent_id')}) {item.get('error')}")
    esc = state.get("recent_escalations") or []
    if esc:
        lines += ["", "## 未处理升级", ""]
        for item in esc:
            lines.append(f"- #{item.get('id')} [{item.get('severity')}] {item.get('reason')}")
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
