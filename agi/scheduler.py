"""Autonomous priority scheduler for the SASES backlog."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time

from . import approvals, backlog, incidents, repair_grants, retention, sources, verify
from .guard import stop_requested
from . import heartbeat
from .local_bridge import _call


def _spawn(task: dict) -> str:
    steps = json.loads(task.get("steps_json") or "[]")
    body = {"node_id": "server" if task.get("verify") else "local", "role": "sub", "name": "backlog: " + str(task.get("goal") or "")[:60],
            "goal": str(task.get("goal") or ""), "status": "queued", "ttl": 600,
            "task": {"steps": steps}}
    result = _call("POST", "/agents/spawn", body)
    return str(result.get("agent_id") or "")


def _approve_steps(conn, task: dict) -> None:
    if not task.get("requires_approval") or not task.get("approval_id"):
        return
    approval = approvals.get(conn, int(task["approval_id"]))
    if not approval or approval.get("status") != "allow":
        return
    steps = json.loads(task.get("steps_json") or "[]")
    for step in steps:
        step.setdefault("args", {})["_approved"] = True
    conn.execute("UPDATE agi_backlog SET steps_json=?,updated_at=? WHERE id=?",
                 (json.dumps(steps, ensure_ascii=False), int(time.time()), task["id"]))
    conn.commit()


def _prepare_high_risk(conn, task: dict) -> None:
    action = str(task.get("grant_action") or "")
    if not action:
        return
    agent_id = "backlog:" + str(task["id"])
    incident_id = incidents.create(conn, agent_id, "local", str(task.get("goal") or ""), "policy")
    repair_grants.issue(conn, incident_id, action, ttl=3600)
    steps = json.loads(task.get("steps_json") or "[]")
    for step in steps:
        args = step.setdefault("args", {})
        args["incident_id"] = incident_id
    conn.execute("UPDATE agi_backlog SET steps_json=?,updated_at=? WHERE id=?",
                 (json.dumps(steps, ensure_ascii=False), int(time.time()), task["id"]))
    conn.commit()


def _agent(agent_id: str) -> dict:
    return _call("GET", "/agents/" + agent_id).get("agent") or {}


def run_once(db_path: str, max_spawn: int = 5) -> dict:
    if stop_requested():
        return {"ok": True, "stopped": True}
    heartbeat.touch("scheduler")
    conn = sqlite3.connect(db_path)
    try:
        backlog.reap_claims(conn, 300)
        sources.refill(conn)
        retention.cleanup()
        for task in backlog.list_status(conn, "waiting_approval", 50):
            if not task.get("approval_id"):
                continue
            approval = approvals.get(conn, int(task["approval_id"]))
            if not approval:
                continue
            if (approval["status"] == "pending"
                    and os.environ.get("SASES_AUTO_APPROVE_OPTIMIZE", "low") in {"1", "low"}
                    and task.get("verify")
                    and int(task.get("risk") or 0) <= 2
                    and str(task.get("goal") or "").startswith("优化代码")):
                approvals.decide(conn, int(task["approval_id"]), "allow", "auto-optimizer")
                approval = approvals.get(conn, int(task["approval_id"])) or approval
            if approval["status"] == "allow":
                _prepare_high_risk(conn, task)
                backlog.set_status(conn, task["id"], "queued")
            elif approval["status"] == "deny":
                backlog.set_status(conn, task["id"], "blocked", reason="approval_denied")
        # Reap finished running tasks.
        for task in backlog.list_status(conn, "running", 50):
            agent = _agent(str(task.get("agent_id") or ""))
            status = str(agent.get("status") or "")
            if status == "done":
                if task.get("verify"):
                    files = json.loads(task.get("verify_files") or "[]")
                    tests = json.loads(task.get("verify_tests") or "[]") or None
                    out = verify.verify(conn, int(task["id"]), tests,
                                        str(task.get("verify_health") or ""))
                    if not out.get("ok") and files:
                        backlog.set_status(conn, task["id"], "failed",
                                           reason="verification_failed")
                        continue
                backlog.set_status(conn, task["id"], "done", agent_id=str(agent.get("agent_id") or ""))
            elif status in {"failed", "cancelled"}:
                backlog.set_status(conn, task["id"], "failed", agent_id=str(agent.get("agent_id") or ""),
                                   reason=str((agent.get("result_json") or ""))[:300])
        spawned = []
        started_agents = []
        for task in backlog.list_ready(conn, 50):
            if len(spawned) >= max_spawn:
                break
            if task.get("requires_account"):
                backlog.set_status(conn, task["id"], "skipped", reason="missing_account")
                continue
            if str(task.get("privacy_level") or "normal") in {"secret", "private"}:
                backlog.set_status(conn, task["id"], "skipped", reason="privacy_blocked")
                continue
            if task.get("requires_approval") and not task.get("approval_id"):
                aid = approvals.create(conn, "backlog.execute",
                                       {"task_id": task["id"], "goal": task.get("goal")},
                                       "backlog task requires approval", risk="high")
                backlog.set_status(conn, task["id"], "waiting_approval", approval_id=aid)
                continue
            if not backlog.claim(conn, task["id"]):
                continue
            _approve_steps(conn, task)
            task = backlog.get(conn, int(task["id"])) or task
            if task.get("verify"):
                verify.begin(conn, int(task["id"]),
                             json.loads(task.get("verify_files") or "[]"))
            agent_id = _spawn(task)
            if agent_id:
                backlog.set_status(conn, task["id"], "running", agent_id=agent_id)
                spawned.append(task["id"])
                started_agents.append(agent_id)
            else:
                backlog.set_status(conn, task["id"], "blocked", reason="spawn_failed")
        return {"ok": True, "spawned": spawned, "agents": started_agents,
                "count": len(spawned)}
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=os.environ.get("SASES_AGI_DB", "data/agi.db"))
    parser.add_argument("--interval", type=int, default=5)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--max-spawn", type=int, default=5)
    args = parser.parse_args()
    if args.once:
        print(json.dumps(run_once(args.db, args.max_spawn), ensure_ascii=False))
        return 0
    while True:
        try:
            out = run_once(args.db, args.max_spawn)
            if out.get("count"):
                print(json.dumps(out, ensure_ascii=False), flush=True)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"},
                             ensure_ascii=False), flush=True)
        time.sleep(max(2, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
