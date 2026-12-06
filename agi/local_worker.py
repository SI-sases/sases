"""Local SASES sub-agent worker.

Runs on the user's desktop, where Chrome/CDP and local files exist. It polls the
main AGI for queued local agents, claims one, executes its task package, and
posts progress/result back.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
import urllib.request
from pathlib import Path

from .executor import execute
from .package import TaskPackage
from .planner import plan
from . import local_outbox
from .tools import build_default_registry
from .worker import _read_only

MAX_SELF_CHECK_RETRIES = 2


def _call(server: str, token: str, method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body or {}, ensure_ascii=False).encode() if method != "GET" else None
    req = urllib.request.Request(server.rstrip("/") + path, data=data, method=method,
                                 headers={"Accept": "application/json",
                                          "Content-Type": "application/json",
                                          "X-SASES-AGI-Token": token})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8") or "{}")


def _local_runtime_online(server: str, token: str) -> bool:
    try:
        data = _call(server, token, "GET", "/local-worker/status")
        now = time.time()
        for w in data.get("workers") or []:
            if w.get("owner") == "local-runtime" and now - float(w.get("last_seen") or 0) < 60:
                return True
    except Exception:
        pass
    return False


def _execute(server: str, token: str, registry, agent_id: str, steps: list[dict],
             goal: str, on_step=None, defer_finish: bool = False,
             should_continue=None, owner: str = "local-worker") -> dict:
    try:
        _call(server, token, "POST", f"/agents/{agent_id}/progress", {"progress": "本地执行中"})
    except Exception:
        pass
    from .loop_guard import check_steps
    loop = check_steps(steps)
    if loop:
        result = {"ok": False, "error": "loop_detected", "loop": loop}
        try:
            if not defer_finish:
                _call(server, token, "POST", f"/agents/{agent_id}/finish",
                      {"status": "failed", "result": result})
        except Exception:
            pass
        return {"ok": False, "claimed": True, "agent_id": agent_id,
                "status": "failed", "result": result}
    package = TaskPackage(goal=goal, node_id="local", acceptance=["local result reported"],
                          steps=steps, tools_allowed=[s.get("tool") for s in steps])
    conn = sqlite3.connect(":memory:")
    _old_agent = os.environ.get("SASES_AGENT_ID")
    os.environ["SASES_AGENT_ID"] = agent_id
    _retries = 0
    try:
        while True:
            result = execute(package, registry, conn, owner=owner, profile="sub",
                             on_step=on_step, should_continue=should_continue)
            if result.get("ok") or result.get("error") == "approval_required":
                break
            if _retries >= MAX_SELF_CHECK_RETRIES:
                break
            _retries += 1
            time.sleep(1)
    finally:
        if _old_agent is None:
            os.environ.pop("SASES_AGENT_ID", None)
        else:
            os.environ["SASES_AGENT_ID"] = _old_agent
    result["self_check_retries"] = _retries
    if not result.get("ok"):
        result["reported_to_main"] = True
    status = "done" if result.get("ok") else "failed"
    try:
        if not defer_finish:
            _call(server, token, "POST", f"/agents/{agent_id}/finish", {"status": status, "result": result})
    except Exception:
        if not defer_finish:
            local_outbox.add(agent_id, status, result)
            result["outboxed"] = True
    return {"ok": bool(result.get("ok")), "claimed": True, "agent_id": agent_id, "status": status, "result": result}


def _run_approved(server: str, token: str, registry) -> dict:
    rows = _call(server, token, "GET", "/approvals/approved").get("approvals", [])
    for row in rows:
        if row.get("tool") != "agent.execute":
            continue
        try:
            payload = json.loads(row.get("args_json") or "{}")
        except json.JSONDecodeError:
            continue
        agent_id = str(payload.get("agent_id") or "")
        steps = payload.get("steps") or []
        if not agent_id or not steps:
            continue
        agent = _call(server, token, "GET", f"/agents/{agent_id}").get("agent", {})
        if str(agent.get("node_id") or "") not in ("local", "desktop"):
            continue
        result = _execute(server, token, registry, agent_id, steps,
                          str(agent.get("goal") or "local task"))
        _call(server, token, "POST", "/approvals/executed", {"id": int(row["id"])})
        return result
    return {"ok": True, "claimed": False}


def run_once(server: str, token: str, registry=None, base_url: str = "", owner: str = "local-worker") -> dict:
    registry = registry or build_default_registry()
    approved = _run_approved(server, token, registry)
    if approved.get("agent_id"):
        return approved
    listing = _call(server, token, "GET", "/agents")
    queued = [a for a in listing.get("agents", [])
              if a.get("status") == "queued" and str(a.get("node_id") or "") in ("local", "desktop") and str(a.get("kind") or "subagent") == "subagent"]
    if not queued:
        return {"ok": True, "claimed": False}
    # local-runtime owns the single local lane; local-worker handles overflow only.
    if len(queued) <= 1 and _local_runtime_online(server, token):
        return {"ok": True, "claimed": False, "deferred_to": "local-runtime"}
    agent = queued[0]
    agent_id = str(agent.get("agent_id") or "")
    if not _call(server, token, "POST", f"/agents/{agent_id}/claim",
                 {"owner": owner, "ttl": 300}).get("ok"):
        return {"ok": True, "claimed": False}
    try:
        task = json.loads(agent.get("task_json") or "{}")
    except json.JSONDecodeError:
        task = {}
    goal = str(agent.get("goal") or task.get("goal") or "local task")
    steps = task.get("steps") if isinstance(task.get("steps"), list) else []
    if not steps:
        steps = plan(goal, registry, base_url or "http://127.0.0.1:8001", 5).get("steps") or []
    safe, reason = _read_only(registry, steps)
    if not safe:
        approval = _call(server, token, "POST", "/approvals", {
            "tool": "agent.execute",
            "args": {"agent_id": agent_id, "steps": steps},
            "description": f"{goal}: {reason}",
            "risk": "high",
        })
        _call(server, token, "POST", f"/agents/{agent_id}/progress", {"progress": "等待审批"})
        _call(server, token, "POST", f"/agents/{agent_id}/finish",
              {"status": "needs_approval", "result": {"ok": False, "approval_id": approval.get("approval_id"),
                                                       "reason": reason}})
        return {"ok": True, "claimed": True, "agent_id": agent_id,
                "status": "needs_approval", "approval_id": approval.get("approval_id")}
    return _execute(server, token, registry, agent_id, steps, goal, owner=owner)


def _worker_loop(args, token: str, registry, index: int) -> None:
    owner = "local-worker" + ("" if index == 0 else "-" + str(index))
    failures = 0
    while True:
        try:
            outcome = run_once(args.server, token, owner=owner)
            failures = 0
            _call(args.server, token, "POST", "/local-worker/status", {
                "owner": owner,
                "current_agent": outcome.get("agent_id"),
                "claimed": outcome.get("claimed"),
            })
            print(json.dumps(outcome, ensure_ascii=False), flush=True)
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
            print(json.dumps({"ok": False, "error": error}, ensure_ascii=False), flush=True)
            # Keep the worker visible to the control plane even when polling fails.
            try:
                _call(args.server, token, "POST", "/local-worker/status", {
                    "owner": owner,
                    "current_agent": None,
                    "claimed": False,
                    "error": error[:500],
                })
            except Exception:
                pass
            failures += 1
        if not args.loop:
            return
        delay = max(0.5, args.interval)
        if failures:
            delay = min(30.0, delay * (2 ** min(failures, 5)))
        time.sleep(delay)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="http://127.0.0.1:8099")
    parser.add_argument("--token-file", default="data/agi.token")
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--workers", type=int, default=0)
    args = parser.parse_args()
    token = Path(args.token_file).read_text(encoding="utf-8").strip()
    registry = build_default_registry()
    if args.workers <= 0:
        try:
            from core.services.capacity_service import subagent_limit
            args.workers = subagent_limit()
        except Exception:
            args.workers = 1
    args.workers = max(1, min(int(args.workers), 4))
    if args.loop and args.workers > 1:
        import threading
        threads = [threading.Thread(target=_worker_loop, args=(args, token, registry, i), daemon=True, name=f"local-worker-{i}") for i in range(args.workers)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        return 0
    _worker_loop(args, token, registry, 0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
