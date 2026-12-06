"""Local SASES L3 handoff consumer: claim, plan, execute, report."""
from __future__ import annotations

import argparse
import json
import os
import os
import socket
import sqlite3
import time
from pathlib import Path

from . import planner
from .executor import execute
from .local_worker import _call
from .package import TaskPackage
from .tools import build_default_registry


def _dedupe(steps: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for step in steps:
        key = str(step.get("tool")) + ":" + json.dumps(step.get("args") or {},
                                                      ensure_ascii=False, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        out.append(step)
    return out


def once(server: str, token: str, owner: str = "local-sases") -> int:
    registry = build_default_registry()
    items = _call(server, token, "GET", "/handoff/pending").get("items") or []
    done = 0
    for item in items:
        hid = int(item["id"])
        if not _call(server, token, "POST", f"/handoff/{hid}/claim",
                     {"owner": owner, "ttl": 900}).get("ok"):
            continue
        try:
            task = json.loads(item.get("task_json") or "{}")
        except json.JSONDecodeError:
            task = {}
        goal = str(item.get("goal") or task.get("goal") or "handoff task")
        steps = _dedupe(task.get("steps") or [])
        if not steps:
            planned = planner.plan(goal, registry, server, 5)
            steps = _dedupe(planned.get("steps") or [])
        if not steps:
            _call(server, token, "POST", f"/handoff/{hid}/fail",
                  {"error": "no executable steps"})
            done += 1
            continue
        package = TaskPackage(goal=goal, node_id="local",
                              acceptance=["handoff result reported"],
                              steps=steps,
                              tools_allowed=[s.get("tool") for s in steps])
        try:
            result = execute(package, registry, sqlite3.connect(":memory:"),
                             owner=owner, profile="sub")
        except Exception as exc:  # noqa: BLE001
            result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        if result.get("ok"):
            _call(server, token, "POST", f"/handoff/{hid}/resolve", {"result": result})
        else:
            _call(server, token, "POST", f"/handoff/{hid}/fail", {"error": result.get("error") or "failed"})
        done += 1
    return done


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default=os.environ.get("SASES_AGI_URL", "http://127.0.0.1:8099"))
    parser.add_argument("--token", default=os.environ.get("SASES_AGI_TOKEN", ""))
    parser.add_argument("--owner", default="local-sases")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--interval", type=int, default=30)
    args = parser.parse_args()
    lock = None
    if not args.once:
        Path("data").mkdir(exist_ok=True)
        lock = open("data/local_handoff.lock", "a+")
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except Exception:
            print(json.dumps({"ok": False, "error": "local handoff already running"}, ensure_ascii=False))
            return 0
    token = args.token
    if not token:
        try:
            token = Path("data/agi.fleet.token").read_text(encoding="utf-8").strip()
        except Exception:
            token = ""
    while True:
        try:
            print(json.dumps({"handled": once(args.server, token, args.owner)}, ensure_ascii=False),
                  flush=True)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False), flush=True)
        if args.once:
            return 0
        time.sleep(max(2, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
