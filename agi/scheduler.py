"""Autonomous priority scheduler for the SASES backlog."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time

from . import backlog
from .guard import stop_requested
from .local_bridge import _call


def _spawn(task: dict) -> str:
    steps = json.loads(task.get("steps_json") or "[]")
    body = {"node_id": "local", "role": "sub", "name": "backlog: " + str(task.get("goal") or "")[:60],
            "goal": str(task.get("goal") or ""), "status": "queued", "ttl": 600,
            "task": {"steps": steps}}
    result = _call("POST", "/agents/spawn", body)
    return str(result.get("agent_id") or "")


def _agent(agent_id: str) -> dict:
    return _call("GET", "/agents/" + agent_id).get("agent") or {}


def run_once(db_path: str, max_spawn: int = 5) -> dict:
    if stop_requested():
        return {"ok": True, "stopped": True}
    conn = sqlite3.connect(db_path)
    try:
        # Reap finished running tasks.
        for task in backlog.list_status(conn, "running", 50):
            agent = _agent(str(task.get("agent_id") or ""))
            status = str(agent.get("status") or "")
            if status == "done":
                backlog.set_status(conn, task["id"], "done", agent_id=str(agent.get("agent_id") or ""))
            elif status in {"failed", "cancelled"}:
                backlog.set_status(conn, task["id"], "failed", agent_id=str(agent.get("agent_id") or ""),
                                   reason=str((agent.get("result_json") or ""))[:300])
        spawned = []
        for task in backlog.list_ready(conn, 50):
            if len(spawned) >= max_spawn:
                break
            if task.get("requires_account"):
                backlog.set_status(conn, task["id"], "skipped", reason="missing_account")
                continue
            if str(task.get("privacy_level") or "normal") in {"secret", "private"}:
                backlog.set_status(conn, task["id"], "skipped", reason="privacy_blocked")
                continue
            agent_id = _spawn(task)
            if agent_id:
                backlog.set_status(conn, task["id"], "running", agent_id=agent_id)
                spawned.append(task["id"])
            else:
                backlog.set_status(conn, task["id"], "blocked", reason="spawn_failed")
        return {"ok": True, "spawned": spawned, "count": len(spawned)}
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
