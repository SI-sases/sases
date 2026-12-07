#!/usr/bin/env python3
"""Project external main-AGI incidents into the local feedback inbox."""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

from core.services import feedback_inbox_service


def _token() -> str:
    token = os.environ.get("SASES_AGI_TOKEN", "").strip()
    if token:
        return token
    for path in (Path("data/agi.fleet.token"), Path("data/agi.token")):
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
    return ""


def main() -> int:
    base = os.environ.get("SASES_AGI_URL", "http://10.0.0.3:8099").rstrip("/")
    req = urllib.request.Request(base + "/incidents", headers={"X-SASES-AGI-Token": _token()})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8") or "{}")
    added = 0
    for item in (data.get("incidents") or []):
        status = str(item.get("status") or "")
        if status in ("resolved", "duplicate"):
            continue
        feedback_inbox_service.add(
            conversation_id=item.get("conversation_id"),
            source="incident", severity=str(item.get("severity") or "P1"),
            title="incident #" + str(item.get("id")),
            body=json.dumps(item, ensure_ascii=False)[:3000],
            dedupe_key="incident:" + str(item.get("id")),
        )
        added += 1
    print(json.dumps({"ok": True, "received": added, "base": base}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
