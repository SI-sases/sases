"""Detect failed or stuck local/cloud agents and escalate to the commander."""
from __future__ import annotations

import json
import sqlite3
import time

from . import escalation, incidents, platform_quota, notifications, agents as agents_store

PLATFORM_LIMIT = ("upload limit", "quota", "daily limit", "上传上限", "每日上传", "上传次数", "达到上限", "次数限制", "limit reached", "platform_limit")
LOGIN = ("login", "logged out", "unauthorized", "登录", "掉线")
PERMISSION = ("permission", "forbidden", "403", "权限", "禁止")
TIMEOUT = ("timeout", "timed out", "超时")


def classify(error: str) -> str:
    low = str(error or "").lower()
    if any(w in low for w in PLATFORM_LIMIT):
        return "platform_limit"
    if any(w in low for w in LOGIN):
        return "login"
    if any(w in low for w in PERMISSION):
        return "permission"
    if any(w in low for w in TIMEOUT):
        return "timeout"
    return "execution"


def recommendation(kind: str) -> str:
    return {
        "platform_limit": "等待平台配额恢复，不要重试；可切换其他平台。",
        "login": "需要重新登录平台账号。",
        "permission": "检查账号权限或平台限制。",
        "timeout": "检查网络/浏览器状态，必要时重试一次。",
        "execution": "查看失败截图和页面文本，修正步骤后重试。",
    }.get(kind, "查看子智能体结果并决定是否重试。")


def _conversation_id(agent: dict) -> int | None:
    try:
        ctx = json.loads(agent.get("context_json") or "{}")
    except json.JSONDecodeError:
        return None
    cid = ctx.get("conversation_id")
    try:
        return int(cid) if cid is not None else None
    except (TypeError, ValueError):
        return None


def _already_open(conn: sqlite3.Connection, agent_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM agi_escalations WHERE status='open' AND reason LIKE ? LIMIT 1",
        (f"%{agent_id}%",),
    ).fetchone()
    return bool(row)


def _quota_platform(agent: dict) -> str:
    try:
        task = json.loads(agent.get("task_json") or "{}")
    except json.JSONDecodeError:
        return ""
    for step in task.get("steps") or []:
        if step.get("tool") == "adapter.run":
            return str((step.get("args") or {}).get("adapter") or "").lower()
    return ""


def _ensure_failure_notification(conn: sqlite3.Connection, reason: str, severity: str) -> None:
    if "子智能体" not in reason:
        return
    msg = "⚠️ " + reason
    row = conn.execute("SELECT 1 FROM agi_notifications WHERE message=? LIMIT 1", (msg,)).fetchone()
    if not row:
        notifications.create_dedup(conn, msg, None, severity, cooldown=3600)


def _notify_open_escalations(conn: sqlite3.Connection) -> None:
    try:
        rows = conn.execute(
            "SELECT reason,severity FROM agi_escalations WHERE status='open' ORDER BY id DESC LIMIT 50"
        ).fetchall()
    except sqlite3.OperationalError:
        return
    for reason, severity in rows:
        _ensure_failure_notification(conn, str(reason), str(severity))


def _check_quota_recovery(conn: sqlite3.Connection) -> None:
    for row in platform_quota.list_expired(conn):
        notifications.create(conn, f"平台配额已恢复：{row['platform']}", None, "info")
        platform_quota.remove(conn, row["platform"])


def scan(conn: sqlite3.Connection, stale_seconds: int = 600,
         recent_seconds: int = 3600) -> list[dict]:
    escalation.ensure_schema(conn)
    notifications.ensure_schema(conn)
    _notify_open_escalations(conn)
    _check_quota_recovery(conn)
    created = []
    try:
        agents = conn.execute("SELECT * FROM agi_agents").fetchall()
    except sqlite3.OperationalError:
        return created
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agi_agents)")]
    for row in agents:
        agent = dict(zip(cols, row))
        agent_id = str(agent.get("agent_id") or "")
        if not agent_id:
            continue
        status = str(agent.get("status") or "")
        reason = ""
        severity = "high"
        if status == "failed":
            updated = int(agent.get("updated_at") or 0)
            old = bool(updated and time.time() - updated > recent_seconds)
            err = str(agent.get("result_json") or "")[:500]
            kind = classify(err)
            name = str(agent.get("name") or agent_id)
            consecutive = conn.execute(
                "SELECT COUNT(*) FROM agi_agents WHERE status='failed' AND name=?", (name,)).fetchone()[0]
            reason = f"子智能体失败 [{kind}] `{name}` ({agent_id}): {err}"
            incident_id = incidents.create(
                conn, agent_id, str(agent.get("node_id") or "local"),
                str(agent.get("goal") or ""), err, str(agent.get("trace_id") or ""),
                signal={"source": "monitor", "consecutive": int(consecutive)})
            if kind == "platform_limit" and "quota exhausted" not in err.lower():
                platform = next((p for p in ("youtube", "douyin", "bilibili", "reddit")
                                 if p in name.lower() or p in err.lower()), "unknown")
                platform_quota.record(conn, platform, err[:300])
            severity = "critical" if (kind in ("platform_limit", "login", "permission") or consecutive >= 3) else "high"
            if old:
                continue
        elif status == "needs_approval":
            reason = f"子智能体等待审批 `{agent.get('name') or agent_id}` ({agent_id})"
            severity = "medium"
        elif status == "quota_blocked":
            platform = _quota_platform(agent)
            if platform and not any(q["platform"] == platform for q in platform_quota.list_active(conn)):
                agents_store.requeue(conn, agent_id)
                notifications.create(conn, f"配额已恢复，重新排队：{agent.get('name') or agent_id}",
                                     None, "info")
            continue
        elif status == "active":
            last = int(agent.get("last_seen") or agent.get("updated_at") or 0)
            if last and time.time() - last > stale_seconds:
                reason = f"子智能体可能卡死 `{agent.get('name') or agent_id}` ({agent_id})"
                severity = "high"
        if not reason:
            continue
        if status == "failed":
            existing = conn.execute(
                "SELECT id FROM agi_escalations WHERE status='open' AND reason LIKE ? "
                "AND reason LIKE '子智能体失败%' LIMIT 1",
                (f"%{agent_id}%",)).fetchone()
        else:
            existing = conn.execute(
                "SELECT id FROM agi_escalations WHERE status='open' AND reason LIKE ? LIMIT 1",
                (f"%{agent_id}%",)).fetchone()
        if existing:
            if status == "failed" and incident_id:
                incidents.set_escalation(conn, incident_id, int(existing[0]))
            continue
        eid = escalation.create(conn, str(agent.get("node_id") or "local"), reason,
                                severity, json.dumps({"agent_id": agent_id}, ensure_ascii=False))
        if status == "failed" and incident_id:
            incidents.set_escalation(conn, incident_id, eid)
        kind = "platform_limit" if "platform_limit" in reason else (
            "login" if "login" in reason else ("permission" if "permission" in reason else (
                "timeout" if "timeout" in reason else "execution")))
        suffix = "\n连续失败：{} 次".format(consecutive) if status == "failed" and consecutive >= 3 else ""
        notifications.create(conn, "⚠️ " + reason + "\n建议：" + recommendation(kind) + suffix,
                             _conversation_id(agent), severity)
        created.append({"id": eid, "agent_id": agent_id, "reason": reason,
                        "severity": severity, "incident_id": incident_id if status == "failed" else 0})
    return created
