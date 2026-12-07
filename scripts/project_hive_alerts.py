#!/usr/bin/env python3
"""Project Hive alerts into the local feedback inbox (read-only on Hive)."""
from __future__ import annotations

import json
import os
import urllib.request

from core.services import feedback_inbox_service


def fetch(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8") or "{}")


def main() -> int:
    base = os.environ.get("SASES_HIVE_URL", "http://10.0.0.1:8001").rstrip("/")
    data = fetch(base + "/hive/alerts")
    added = 0
    for alert in (data.get("alerts") or []):
        if alert.get("resolved_at"):
            continue
        raw = str(alert.get("payload_json") or "")
        low = raw.lower()
        severity = "high" if any(x in low for x in
                                 ("connectionreset", "timeout", "refused", "error")) else "P2"
        feedback_inbox_service.add(
            conversation_id=None, source="hive", severity=severity,
            title="Hive 告警 #" + str(alert.get("id")),
            body=raw[:3000],
            dedupe_key="hive_alert:" + str(alert.get("id")),
        )
        added += 1
    print(json.dumps({"ok": True, "received": added, "base": base}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
