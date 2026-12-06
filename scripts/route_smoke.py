"""Smoke-test the main AGI route contract."""
from __future__ import annotations

import json
import os
import urllib.request

BASE = os.environ.get("SASES_AGI_URL", "http://127.0.0.1:8099").rstrip("/")
TOKEN = os.environ.get("SASES_AGI_TOKEN", "")
PATHS = [
    "/agents",
    "/incidents",
    "/context/none",
    "/observability",
    "/approvals",
    "/approvals/approved",
    "/worker/status",
    "/local-worker/status",
    "/notifications",
    "/escalations",
    "/leader",
    "/nodes",
    "/events?limit=2",
    "/backlog",
]


def get(path: str) -> int:
    req = urllib.request.Request(BASE + path, headers={"X-SASES-AGI-Token": TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except Exception:
        return 0


def main() -> int:
    failed = []
    for path in PATHS:
        code = get(path)
        print(f"{code} {path}")
        if code not in (200, 404):
            failed.append((path, code))
    print(json.dumps({"ok": not failed, "failed": failed}, ensure_ascii=False))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
