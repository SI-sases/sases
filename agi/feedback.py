"""One consolidated feedback message for the commander."""
from __future__ import annotations

import sqlite3

from . import agents, approvals, escalation, incidents, notifications


def summary(conn: sqlite3.Connection, limit: int = 5) -> dict:
    agents.ensure_schema(conn)
    incidents.ensure_schema(conn)
    approvals.ensure_schema(conn)
    failed = conn.execute(
        "SELECT name,agent_id,substr(result_json,1,160) FROM agi_agents "
        "WHERE status='failed' ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
    escalated = incidents.list_by_status(conn, "escalated", limit)
    blocked = conn.execute(
        "SELECT name,agent_id,progress FROM agi_agents "
        "WHERE status='blocked' ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
    pending = approvals.list_pending(conn, limit)
    lines = []
    if failed:
        lines.append("失败任务：")
        for row in failed:
            lines.append(f"- {row[0]} ({row[1]}) {row[2]}")
    if escalated:
        lines.append("已升级：")
        for row in escalated:
            lines.append(f"- #{row['id']} {row['failure_type']} {row['agent_id']}")
    if blocked:
        lines.append("被阻塞：")
        for row in blocked:
            lines.append(f"- {row[0]} ({row[1]}) {row[2] or ''}")
    if pending:
        lines.append("待处理审批：")
        for row in pending:
            lines.append(f"- #{row['id']} {row.get('description') or row.get('tool')}")
    return {"ok": True, "message": "\n".join(lines), "failed": len(failed),
            "escalated": len(escalated), "blocked": len(blocked), "pending": len(pending)}


def publish(conn: sqlite3.Connection, conversation_id: int | None = None,
            severity: str = "high") -> int:
    data = summary(conn)
    if not data["message"]:
        return 0
    message = "SASES 需要你处理\n\n" + data["message"]
    return notifications.create_dedup(conn, message, conversation_id, severity, cooldown=300)


def resolve(conn: sqlite3.Connection, escalation_id: int) -> bool:
    return escalation.resolve(conn, escalation_id)
