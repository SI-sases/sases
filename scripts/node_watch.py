"""Read-only node watch: when /nodes reports error, inspect /events for details."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

BASE = os.environ.get("SASES_AGI_URL", "http://127.0.0.1:8099").rstrip("/")
TOKEN = os.environ.get("SASES_AGI_TOKEN", "")
if not TOKEN:
    try:
        TOKEN = Path("data/agi.fleet.token").read_text(encoding="utf-8").strip()
    except Exception:
        TOKEN = ""


def get(path: str) -> dict:
    req = Request(BASE + path, headers={"X-SASES-AGI-Token": TOKEN})
    with urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8") or "{}")


def post(path: str, body: dict) -> dict:
    req = Request(BASE + path, data=json.dumps(body).encode(), method="POST",
                  headers={"Content-Type": "application/json",
                           "X-SASES-AGI-Token": TOKEN})
    with urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8") or "{}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    nodes = get("/nodes").get("nodes") or []
    bad = [n for n in nodes if n.get("health") == "error"]
    result = {"bad": bad, "events": []}
    if bad:
        events = get("/events?limit=100").get("events") or []
        bad_ids = {n.get("node_id") for n in bad}
        result["events"] = [e for e in events if e.get("node_id") in bad_ids][:20]
    if args.apply and bad:
        open_escalations = get("/escalations").get("escalations") or []
        for node in bad:
            nid = node.get("node_id")
            recent = [e for e in result["events"] if e.get("node_id") == nid
                      and e.get("severity") == "error"
                      and int(e.get("created_at") or 0) >= int(time.time()) - 600]
            if len(recent) < 3:
                continue
            reason = "repeated node errors: " + str(nid)
            if not any(x.get("node_id") == nid and x.get("reason") == reason
                       for x in open_escalations):
                result.setdefault("created", []).append(post("/escalations", {
                    "node_id": nid, "reason": reason, "severity": "high",
                    "evidence": {"count": len(recent), "last": recent[0].get("message")}}))
            result.setdefault("created", []).append(post("/incidents", {
                "agent_id": "node:" + str(nid), "node_id": nid,
                "goal": "repeated node errors", "error": str(recent[0].get("message") or ""),
                "signal": {"count": len(recent)}}))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
