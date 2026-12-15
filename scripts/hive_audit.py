#!/usr/bin/env python3
"""Read-only Hive audit using the dedicated read token."""
from __future__ import annotations

import json
import os
import urllib.request
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

NODES = {
    "hz": "http://10.0.0.1:8001",
    "peer": "http://10.0.0.2:8001",
    "sz": "http://10.0.0.3:8001",
}


def _token() -> str:
    token = os.environ.get("HIVE_READ_TOKEN", "").strip()
    if token:
        return token
    try:
        return Path("data/hive.read.token").read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def _get(base: str, path: str, token: str) -> dict:
    req = urllib.request.Request(base + path, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8") or "{}")


def main() -> int:
    token = _token()
    if not token:
        print(json.dumps({"ok": False, "error": "HIVE_READ_TOKEN missing"}, ensure_ascii=False))
        return 1
    out = {"ok": True, "nodes": {}}
    for name, base in NODES.items():
        item = {}
        for path in ("/health", "/version", "/hive/status", "/hive/reconcile", "/hive/fence", "/hive/alerts", "/hive/anchors"):
            try:
                item[path] = _get(base, path, token)
            except Exception as exc:
                item[path] = {"error": str(exc)[:300]}
        out["nodes"][name] = item
    print(json.dumps(out, ensure_ascii=False, indent=2))
    try:
        from core.db import init_db
        from core.services import ops_inspection_service
        init_db()
        findings = ops_inspection_service.findings_from_hive_audit(out)
        ops_inspection_service.record_inspection(findings, raw=out, scope="hive_daily")
    except Exception as exc:
        print("[inspection] record skipped: " + str(exc), file=sys.stderr)
    try:
        from scripts.ops_host_snapshot import run_and_record
        run_and_record()
    except Exception as exc:
        print("[host-snapshot] skipped: " + str(exc), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
