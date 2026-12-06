"""Local SASES orchestrator: consume DSH commands and dispatch SASES work."""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from .local_worker import _call

PAUSE_FILE = Path("data/local_orchestrator.pause")


def _apply(server: str, token: str, item: dict) -> dict:
    command = item.get("command")
    if command == "pause":
        PAUSE_FILE.parent.mkdir(parents=True, exist_ok=True)
        PAUSE_FILE.write_text("1", encoding="utf-8")
        return {"ok": True, "paused": True}
    if command == "resume":
        PAUSE_FILE.unlink(missing_ok=True)
        return {"ok": True, "paused": False}
    if command == "request_report":
        return _call(server, token, "GET", "/feedback")
    return {"ok": True, "ignored": command}


def once(server: str, token: str, owner: str = "local-orchestrator", node_id: str = "") -> dict:
    result = {"commands": 0, "dispatched": None}
    pending = _call(server, token, "GET", "/control/commands").get("items") or []
    for item in pending:
        if not _call(server, token, "POST", f"/control/commands/{item['id']}/ack", {}).get("ok"):
            continue
        try:
            applied = _apply(server, token, item)
        except Exception as exc:  # noqa: BLE001
            applied = {"ok": False, "error": str(exc)}
        _call(server, token, "POST", f"/control/commands/{item['id']}/result", applied)
        result["commands"] += 1
    if PAUSE_FILE.exists():
        return result
    query = ("?node_id=" + node_id) if node_id else ""
    item = _call(server, token, "GET", "/next-action" + query)
    if item.get("kind") == "task":
        dispatched = _call(server, token, "POST",
                            f"/next-action/{item['id']}/dispatch",
                            {"owner": owner})
        if dispatched.get("ok"):
            result["dispatched"] = dispatched
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default=os.environ.get("SASES_AGI_URL", "http://127.0.0.1:8099"))
    parser.add_argument("--token", default=os.environ.get("SASES_AGI_TOKEN", ""))
    parser.add_argument("--owner", default="local-orchestrator")
    parser.add_argument("--node-id", default=os.environ.get("SASES_NODE_ID", ""))
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--interval", type=int, default=30)
    args = parser.parse_args()
    token = args.token
    if not token:
        try:
            token = Path("data/agi.fleet.token").read_text(encoding="utf-8").strip()
        except Exception:
            token = ""
    lock = None
    if not args.once:
        Path("data").mkdir(exist_ok=True)
        lock = open("data/local_orchestrator.lock", "a+")
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except Exception:
            print(json.dumps({"ok": False, "error": "local orchestrator already running"}, ensure_ascii=False))
            return 0
    while True:
        try:
            print(json.dumps(once(args.server, token, args.owner, args.node_id), ensure_ascii=False), flush=True)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False), flush=True)
        if args.once:
            return 0
        time.sleep(max(2, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
