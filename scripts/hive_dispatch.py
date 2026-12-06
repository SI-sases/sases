"""Dispatch pending Hive outbox events to peers."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.services.hive_event_service import dispatch_once, stats


def main() -> int:
    result = dispatch_once()
    state = stats()
    print(json.dumps(result, ensure_ascii=False))
    if state.get("dead_letters", 0) > 0:
        import os, urllib.request
        hook = os.environ.get("SASES_HIVE_DEAD_WEBHOOK", "").strip()
        if hook:
            try:
                req = urllib.request.Request(hook, data=json.dumps(state, ensure_ascii=False).encode(),
                                             method="POST", headers={"Content-Type": "application/json"})
                urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=8).read()
            except Exception as exc:
                print("[hive-dispatch] dead webhook failed: " + str(exc))
    return 1 if result.get("errors") else 0


if __name__ == "__main__":
    raise SystemExit(main())
