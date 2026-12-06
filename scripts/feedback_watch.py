"""Poll SASES feedback and acknowledge it for the DSH operator."""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from pathlib import Path

BASE = os.environ.get("SASES_AGI_URL", "http://127.0.0.1:8099").rstrip("/")
TOKEN = os.environ.get("SASES_AGI_TOKEN", "")
if not TOKEN:
    try:
        TOKEN = Path("data/agi.fleet.token").read_text(encoding="utf-8").strip()
    except Exception:
        TOKEN = ""


def call(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body or {}).encode() if method != "GET" else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          "X-SASES-AGI-Token": TOKEN})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8") or "{}")


def once() -> int:
    data = call("GET", "/feedback/pending?channel=dsh")
    items = data.get("items") or []
    for item in items:
        print(json.dumps(item, ensure_ascii=False))
    if items:
        call("POST", "/feedback/ack", {"ids": [int(i["id"]) for i in items]})
    return len(items)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--interval", type=int, default=300)
    args = parser.parse_args()
    while True:
        try:
            once()
        except Exception as exc:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        if not args.loop:
            return 0
        time.sleep(max(30, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
