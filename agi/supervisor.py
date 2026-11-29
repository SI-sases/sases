"""Main-AGI incident supervisor (diagnose phase).

P0: consume incidents created by local runtime, classify and record a repair
plan. It does not execute repairs yet.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import threading
import time

from . import agents, feedback, handoff, incidents, node_health, observability, repair, repair_grants, retry_ledger, retry_policy
from .guard import stop_requested
from . import heartbeat

PLANS = {
    "selector": [{"action": "snapshot"}, {"action": "change_target"}, {"action": "retry"}],
    "transient": [{"action": "retry"}],
    "quota": [{"action": "fallback"}],
    "platform_limit": [{"action": "fallback"}],
    "timeout": [{"action": "increase_timeout"}, {"action": "retry"}],
    "tool_bug": [{"action": "plan_fix", "requires_approval": True}],
    "login": [{"action": "escalate"}],
    "captcha": [{"action": "escalate"}],
    "policy": [{"action": "escalate"}],
    "data": [{"action": "return_to_input"}],
    "loop": [{"action": "cancel"}, {"action": "change_strategy"}, {"action": "retry"}],
    "stalled": [{"action": "inspect_trace"}, {"action": "change_strategy"}],
    "unknown": [{"action": "escalate"}],
}


_SIGNAL_LOCK = threading.Lock()


def detect_loop_signals(conn) -> int | None:
    incidents.ensure_schema(conn)
    report = observability.loop_report(conn)
    open_agents = {row[0] for row in conn.execute(
        "SELECT agent_id FROM agi_incidents WHERE status NOT IN ('resolved','duplicate')")}
    for item in report.get("agents") or []:
        agent_id = str(item.get("agent_id") or "")
        if not agent_id or agent_id in open_agents:
            continue
        return incidents.create(conn, agent_id, "local",
                                str(item.get("goal") or ""),
                                "loop_suspected: " + str(item.get("signals") or {}),
                                signal=item.get("signals") or {})
    return None


def detect_stalled(conn, threshold: int = 300) -> int | None:
    incidents.ensure_schema(conn)
    now = int(time.time())
    open_agents = {row[0] for row in conn.execute(
        "SELECT agent_id FROM agi_incidents WHERE status NOT IN ('resolved','duplicate')")}
    for agent in agents.list_agents(conn):
        if agent.get("status") not in {"active", "queued"}:
            continue
        seen = int(agent.get("last_seen") or 0)
        if seen and now - seen > threshold and agent.get("agent_id") not in open_agents:
            return incidents.create(conn, str(agent.get("agent_id") or ""),
                                    str(agent.get("node_id") or "local"),
                                    str(agent.get("goal") or ""),
                                    f"stalled: no progress for {now - seen}s",
                                    str(agent.get("trace_id") or ""))
    return None


def run_once(db_path: str) -> dict:
    if stop_requested():
        return {"ok": True, "stopped": True, "processed": 0}
    conn = sqlite3.connect(db_path)
    try:
        heartbeat.touch("supervisor")
        repair_grants.cleanup(conn)
        node_health.park_offline_queued(conn)
        if retry_policy.circuit_open(conn):
            return {"ok": True, "circuit_open": True, "processed": 0}
        with _SIGNAL_LOCK:
            signal_incident = detect_loop_signals(conn)
            if signal_incident:
                return {"ok": True, "processed": 1, "incident_id": signal_incident,
                        "failure_type": "loop", "source": "signals"}
            stalled = detect_stalled(conn)
            if stalled:
                return {"ok": True, "processed": 1, "incident_id": stalled, "failure_type": "stalled"}
        open_rows = incidents.list_open(conn)
        if open_rows:
            row = open_rows[0]
            if retry_policy.agent_circuit_open(conn, str(row.get("agent_id") or "")):
                incidents.set_status(conn, row["id"], "escalated")
                retry_ledger.record(conn, row["id"], "policy", "agent_circuit",
                                    0, result="escalated", error="agent failure circuit open")
                feedback.publish(conn, row.get("conversation_id"),
                                                 incident_id=int(row["id"]),
                                                 correlation_id=str(row.get("correlation_id") or ""))
                return {"ok": False, "processed": 1, "incident_id": row["id"],
                        "escalated": True, "reason": "agent_circuit"}
            if not incidents.claim(conn, row["id"]):
                return {"ok": False, "processed": 0, "error": "claim failed"}
            failure_type = incidents.classify(str(row.get("error") or ""))
            if not retry_policy.automatic_allowed(row):
                incidents.set_status(conn, row["id"], "escalated")
                retry_ledger.record(conn, row["id"], "policy", "blocked", 0,
                                    result="escalated", error="automatic retry not allowed")
                feedback.publish(conn, row.get("conversation_id"),
                                                 incident_id=int(row["id"]),
                                                 correlation_id=str(row.get("correlation_id") or ""))
                return {"ok": False, "processed": 1, "incident_id": row["id"],
                        "failure_type": failure_type, "escalated": True}
            plan = {"failure_type": failure_type, "actions": PLANS.get(failure_type, PLANS["unknown"])}
            incidents.diagnose(conn, row["id"], failure_type, plan)
            updated = incidents.get(conn, row["id"]) or row
            applied = repair.apply(conn, updated)
            retry_ledger.record(conn, row["id"], "main", str(applied.get("action") or "unknown"),
                                int(updated.get("attempts") or 0),
                                result="ok" if applied.get("ok") else "failed",
                                error=str(applied.get("reason") or ""))
            if not applied.get("ok"):
                if handoff.should_offer(updated):
                    handoff.create(conn, updated)
                else:
                    feedback.publish(conn, row.get("conversation_id"),
                                                     incident_id=int(row["id"]),
                                                     correlation_id=str(row.get("correlation_id") or ""))
            return {"ok": True, "processed": 1, "incident_id": row["id"],
                    "failure_type": failure_type, "plan": plan, "repair": applied}
        repairing = incidents.list_by_status(conn, "repairing", 5)
        if repairing and incidents.claim_repairing(conn, repairing[0]["id"]):
            result = repair.verify(conn, repairing[0])
            if result.get("state") == "waiting":
                incidents.set_status(conn, repairing[0]["id"], "repairing")
            return {"ok": bool(result.get("ok")), "processed": 1,
                    "incident_id": repairing[0]["id"], "verify": result}
        return {"ok": True, "processed": 0}
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=os.environ.get("SASES_AGI_DB", "data/agi.db"))
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval", type=int, default=5)
    parser.add_argument("--workers", type=int,
                        default=int(os.environ.get("SASES_SUPERVISOR_WORKERS", "4")))
    args = parser.parse_args()
    if args.once:
        print(json.dumps(run_once(args.db), ensure_ascii=False))
        return 0

    def worker() -> None:
        while True:
            try:
                result = run_once(args.db)
                if result.get("processed"):
                    print(json.dumps(result, ensure_ascii=False), flush=True)
            except Exception as exc:  # noqa: BLE001
                print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"},
                                 ensure_ascii=False), flush=True)
            time.sleep(max(2, args.interval))

    for _ in range(max(1, min(args.workers, 16))):
        threading.Thread(target=worker, daemon=True).start()
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    raise SystemExit(main())
