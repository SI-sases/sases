"""P1 repair actions for incidents.

Only low-risk actions are automatic: requeue/retry. Login, CAPTCHA and policy
failures are escalated; publishing is never auto-applied here.
"""
from __future__ import annotations

import json
import sqlite3
import time

from . import agent_trace, agents, incidents, repair_grants, retry_ledger, retry_policy


def _sub_retry(conn, incident, action):
    attempt = int(incident.get("sub_attempts") or 0) + 1
    retry_ledger.record(conn, incident["id"], "sub", action, attempt, result="scheduled")
    conn.execute("UPDATE agi_incidents SET sub_attempts=COALESCE(sub_attempts,0)+1 WHERE id=?",
                 (incident["id"],))
    conn.commit()


def apply(conn: sqlite3.Connection, incident: dict) -> dict:
    failure = str(incident.get("failure_type") or "unknown")
    attempts = int(incident.get("attempts") or 0)
    if retry_policy.is_high_risk(incident):
        incidents.set_status(conn, incident["id"], "escalated", attempts)
        return {"ok": False, "action": "escalate", "reason": "high_risk"}
    if attempts >= 2:
        incidents.set_status(conn, incident["id"], "escalated", attempts)
        return {"ok": False, "action": "escalate", "reason": "repair attempts exhausted"}
    if failure in {"login", "captcha", "policy", "data"}:
        incidents.set_status(conn, incident["id"], "escalated", attempts)
        return {"ok": False, "action": "escalate", "reason": f"failure_type={failure}"}
    if failure == "unknown":
        if attempts < 1:
            ok = agents.requeue(conn, str(incident.get("agent_id") or ""))
            incidents.set_status(conn, incident["id"], "repairing" if ok else "escalated",
                                 attempts + 1)
            if ok:
                _sub_retry(conn, incident, "optimize_retry")
            return {"ok": bool(ok), "action": "optimize_retry", "attempts": attempts + 1}
        incidents.set_status(conn, incident["id"], "escalated", attempts)
        return {"ok": False, "action": "escalate", "reason": "unknown_exhausted"}
    if failure == "stalled":
        agent = agents.get_agent(conn, str(incident.get("agent_id") or ""))
        status = str((agent or {}).get("status") or "")
        if status == "queued":
            ok = agents.nudge_queued(conn, str(agent.get("agent_id") or ""))
            incidents.set_status(conn, incident["id"], "repairing" if ok else "escalated",
                                 attempts + 1)
            if ok:
                _sub_retry(conn, incident, "nudge_queued")
            return {"ok": bool(ok), "action": "nudge_queued", "attempts": attempts + 1}
        if status in {"active", "failed"}:
            ok = agents.requeue(conn, str(agent.get("agent_id") or ""))
            incidents.set_status(conn, incident["id"], "repairing" if ok else "escalated",
                                 attempts + 1)
            if ok:
                _sub_retry(conn, incident, "requeue_stalled")
            return {"ok": bool(ok), "action": "requeue_stalled", "attempts": attempts + 1}
        incidents.set_status(conn, incident["id"], "escalated", attempts)
        return {"ok": False, "action": "escalate", "reason": f"stalled_agent_{status or 'missing'}"}
    if failure == "tool_bug":
        return rollback(conn, incident)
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
                if len(steps) <= 1:
                    incidents.set_status(conn, incident["id"], "escalated", attempts)
                    return {"ok": False, "action": "escalate", "reason": "no_strategy_change"}
                # No duplicate step to collapse: drop the trailing step so the
                # next attempt cannot replay the same terminal action.
                unique = steps[:-1]
            _save_baseline(conn, incident["id"], agent)
            task["steps"] = unique
            conn.execute("UPDATE agi_agents SET task_json=?,status='queued',lease_owner=NULL,"
                         "lease_until=NULL,updated_at=? WHERE agent_id=?",
                         (json.dumps(task, ensure_ascii=False), int(time.time()), agent["agent_id"]))
            conn.commit()
            incidents.set_status(conn, incident["id"], "repairing", attempts + 1)
            _sub_retry(conn, incident, "change_strategy")
            return {"ok": True, "action": "change_strategy", "attempts": attempts + 1,
                    "steps_before": len(steps), "steps_after": len(unique)}
        except Exception as exc:  # noqa: BLE001
            incidents.set_status(conn, incident["id"], "escalated", attempts)
            return {"ok": False, "action": "escalate", "reason": str(exc)}
    if failure == "selector":
        changed = _change_target(conn, incident)
        if changed:
            return changed
    if failure in {"selector", "transient", "timeout", "quota", "platform_limit"}:
        ok = agents.requeue(conn, str(incident.get("agent_id") or ""))
        incidents.set_status(conn, incident["id"], "repairing" if ok else "escalated",
                             attempts + 1)
        if ok:
            _sub_retry(conn, incident, "retry")
        return {"ok": bool(ok), "action": "retry", "attempts": attempts + 1}
    incidents.set_status(conn, incident["id"], "escalated", attempts)
    return {"ok": False, "action": "escalate", "reason": "no repair rule"}


def _save_baseline(conn: sqlite3.Connection, incident_id: int, agent: dict) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_repair_baseline (incident_id INTEGER PRIMARY KEY, "
        "agent_id TEXT, task_json TEXT, created_at INTEGER)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO agi_repair_baseline(incident_id,agent_id,task_json,created_at) "
        "VALUES(?,?,?,?)",
        (incident_id, agent.get("agent_id"), agent.get("task_json"), int(time.time())),
    )
    conn.commit()


def rollback(conn: sqlite3.Connection, incident: dict, approved: bool = False) -> dict:
    incident_id = int(incident["id"])
    if not approved and not repair_grants.consume(conn, incident_id, "rollback"):
        approval_id = repair_grants.request_approval(
            conn, incident_id, "rollback", {"agent_id": incident.get("agent_id")})
        return {"ok": False, "action": "waiting_approval", "approval_id": approval_id}
    row = conn.execute("SELECT agent_id,task_json FROM agi_repair_baseline WHERE incident_id=?",
                       (incident_id,)).fetchone()
    if not row:
        incidents.set_status(conn, incident_id, "escalated")
        return {"ok": False, "action": "rollback", "reason": "no_baseline"}
    conn.execute("UPDATE agi_agents SET task_json=?,status='queued',lease_owner=NULL,"
                 "lease_until=NULL,updated_at=? WHERE agent_id=?",
                 (row[1], int(time.time()), row[0]))
    conn.commit()
    incidents.set_status(conn, incident_id, "repairing")
    return {"ok": True, "action": "rollback", "agent_id": row[0]}


def _change_target(conn: sqlite3.Connection, incident: dict) -> dict | None:
    agent = agents.get_agent(conn, str(incident.get("agent_id") or ""))
    if not agent:
        return None
    trace = agent_trace.list_for(conn, str(agent.get("agent_id") or ""))
    if not trace:
        return None
    snapshot = None
    failed = None
    for row in trace:
        result = json.loads(row.get("result_json") or "{}")
        if result.get("elements"):
            snapshot = result
        failed = row
    if not snapshot or not failed:
        return None
    elements = snapshot.get("elements") or []
    args = json.loads(failed.get("args_json") or "{}")
    target = args.get("target") if isinstance(args.get("target"), dict) else {}
    wanted = str(target.get("text") or target.get("name") or "").lower()
    candidate = None
    for element in elements:
        text = str(element.get("text") or "").lower()
        name = str(element.get("name") or "").lower()
        if wanted and (wanted in text or text in wanted or wanted in name or name in wanted):
            candidate = element
            break
    if not candidate:
        return None
    new_target = {"role": candidate.get("role") or "button",
                  "name": candidate.get("name") or candidate.get("text") or target.get("name") or target.get("text")}
    if not new_target["name"]:
        return None
    try:
        task = json.loads(agent.get("task_json") or "{}")
        steps = task.get("steps") or []
        index = int(failed.get("seq") or 1) - 1
        if index >= len(steps):
            return None
        step = dict(steps[index])
        step_args = dict(step.get("args") or {})
        step_args["target"] = new_target
        step["args"] = step_args
        steps[index] = step
        _save_baseline(conn, incident["id"], agent)
        task["steps"] = steps
        conn.execute("UPDATE agi_agents SET task_json=?,status='queued',lease_owner=NULL,"
                     "lease_until=NULL,updated_at=? WHERE agent_id=?",
                     (json.dumps(task, ensure_ascii=False), int(time.time()), agent["agent_id"]))
        conn.commit()
        incidents.set_status(conn, incident["id"], "repairing", int(incident.get("attempts") or 0) + 1)
        return {"ok": True, "action": "change_target", "target": new_target,
                "attempts": int(incident.get("attempts") or 0) + 1}
    except Exception:
        return None


def verify(conn: sqlite3.Connection, incident: dict) -> dict:
    agent = agents.get_agent(conn, str(incident.get("agent_id") or ""))
    if not agent:
        incidents.set_status(conn, incident["id"], "escalated")
        return {"ok": False, "state": "agent_missing"}
    status = str(agent.get("status") or "")
    if status == "done":
        incidents.close(conn, incident["id"], "resolved")
        return {"ok": True, "state": "resolved", "agent_status": status}
    if status == "queued":
        updated = int(agent.get("updated_at") or 0)
        if updated and time.time() - updated > 120:
            incidents.set_status(conn, incident["id"], "escalated",
                                 int(incident.get("attempts") or 0))
            return {"ok": False, "state": "queue_timeout", "agent_status": status}
        return {"ok": False, "state": "waiting", "agent_status": status}
    if status == "failed":
        attempts = int(incident.get("attempts") or 0)
        if attempts < 2:
            incidents.set_status(conn, incident["id"], "open", attempts)
            return {"ok": False, "state": "reopened"}
        incidents.set_status(conn, incident["id"], "escalated", attempts)
        return {"ok": False, "state": "escalated", "agent_status": status}
    return {"ok": False, "state": "waiting", "agent_status": status}
