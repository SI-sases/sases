"""P1 repair actions for incidents.

Only low-risk actions are automatic: requeue/retry. Login, CAPTCHA and policy
failures are escalated; publishing is never auto-applied here.
"""
from __future__ import annotations

import json
import sqlite3
import time

from . import agents, incidents


def apply(conn: sqlite3.Connection, incident: dict) -> dict:
    failure = str(incident.get("failure_type") or "unknown")
    attempts = int(incident.get("attempts") or 0)
    if attempts >= 2:
        incidents.set_status(conn, incident["id"], "escalated", attempts)
        return {"ok": False, "action": "escalate", "reason": "repair attempts exhausted"}
    if failure in {"login", "captcha", "policy", "data", "unknown"}:
        incidents.set_status(conn, incident["id"], "escalated", attempts)
        return {"ok": False, "action": "escalate", "reason": f"failure_type={failure}"}
    if failure == "loop":
        agent = agents.get_agent(conn, str(incident.get("agent_id") or ""))
        if not agent:
            incidents.set_status(conn, incident["id"], "escalated", attempts)
            return {"ok": False, "action": "escalate", "reason": "agent_missing"}
        try:
            task = json.loads(agent.get("task_json") or "{}")
            steps = task.get("steps") or []
            seen = set()
            unique = []
            for step in steps:
                key = str((step or {}).get("tool")) + ":" + json.dumps(
                    (step or {}).get("args") or {}, ensure_ascii=False, sort_keys=True)
                if key in seen:
                    continue
                seen.add(key)
                unique.append(step)
            if len(unique) >= len(steps):
                incidents.set_status(conn, incident["id"], "escalated", attempts)
                return {"ok": False, "action": "escalate", "reason": "no_strategy_change"}
            task["steps"] = unique
            conn.execute("UPDATE agi_agents SET task_json=?,status='queued',lease_owner=NULL,"
                         "lease_until=NULL,updated_at=? WHERE agent_id=?",
                         (json.dumps(task, ensure_ascii=False), int(time.time()), agent["agent_id"]))
            conn.commit()
            incidents.set_status(conn, incident["id"], "repairing", attempts + 1)
            return {"ok": True, "action": "change_strategy", "attempts": attempts + 1,
                    "steps_before": len(steps), "steps_after": len(unique)}
        except Exception as exc:  # noqa: BLE001
            incidents.set_status(conn, incident["id"], "escalated", attempts)
            return {"ok": False, "action": "escalate", "reason": str(exc)}
    if failure in {"selector", "transient", "timeout", "quota", "platform_limit"}:
        ok = agents.requeue(conn, str(incident.get("agent_id") or ""))
        incidents.set_status(conn, incident["id"], "repairing" if ok else "escalated",
                             attempts + 1)
        return {"ok": bool(ok), "action": "retry", "attempts": attempts + 1}
    incidents.set_status(conn, incident["id"], "escalated", attempts)
    return {"ok": False, "action": "escalate", "reason": "no repair rule"}


def verify(conn: sqlite3.Connection, incident: dict) -> dict:
    agent = agents.get_agent(conn, str(incident.get("agent_id") or ""))
    if not agent:
        incidents.set_status(conn, incident["id"], "escalated")
        return {"ok": False, "state": "agent_missing"}
    status = str(agent.get("status") or "")
    if status == "done":
        incidents.close(conn, incident["id"], "resolved")
        return {"ok": True, "state": "resolved", "agent_status": status}
    if status == "failed":
        attempts = int(incident.get("attempts") or 0)
        if attempts < 2:
            incidents.set_status(conn, incident["id"], "open", attempts)
            return {"ok": False, "state": "reopened"}
        incidents.set_status(conn, incident["id"], "escalated", attempts)
        return {"ok": False, "state": "escalated", "agent_status": status}
    return {"ok": False, "state": "waiting", "agent_status": status}
