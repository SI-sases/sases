"""Read-only node watch: when /nodes reports error, inspect /events for details."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen

BASE = os.environ.get("SASES_AGI_URL", "http://10.0.0.3:8099").rstrip("/")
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


def main() -> int:
    nodes = get("/nodes").get("nodes") or []
    bad = [n for n in nodes if n.get("health") == "error"]
    result = {"bad": bad, "events": []}
    if bad:
        events = get("/events?limit=100").get("events") or []
        bad_ids = {n.get("node_id") for n in bad}
        result["events"] = [e for e in events if e.get("node_id") in bad_ids][:20]
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
