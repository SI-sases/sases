"""Compare ledger totals with Hive peers."""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import config
from core.services.credit_ledger_service import ledger_totals


def fetch(peer: str) -> dict:
    req = urllib.request.Request(peer.rstrip("/") + "/hive/ledger/summary",
                                 headers={"Accept": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=8) as resp:
        return json.loads(resp.read().decode() or "{}")


def fetch_status(peer: str) -> dict:
    req = urllib.request.Request(peer.rstrip("/") + "/hive/status", headers={"Accept": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=8) as resp:
        return json.loads(resp.read().decode() or "{}")


def local_events() -> dict:
    from core.services.hive_event_service import stats
    return stats()


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--peer", action="append", default=[])
    parser.add_argument("--events", action="store_true")
    args = parser.parse_args()
    local = ledger_totals().get("totals", {})
    peers = args.peer or list(config.HIVE_PEERS or [])
    mismatches = []
    event_report = []
    for peer in peers:
        try:
            remote = fetch(peer).get("totals", {})
        except Exception as exc:
            mismatches.append({"peer": peer, "error": f"{type(exc).__name__}: {exc}"})
            continue
        keys = sorted(set(local) | set(remote))
        diff = {k: {"local": local.get(k, 0), "remote": remote.get(k, 0)}
                for k in keys if abs(float(local.get(k, 0)) - float(remote.get(k, 0))) > 1e-6}
        if diff:
            mismatches.append({"peer": peer, "diff": diff})
        if args.events:
            try:
                status = fetch_status(peer)
                local_status = local_events()
                event_report.append({"peer": peer, "event_status": {"local": local_status, "remote": status}})
            except Exception as exc:
                event_report.append({"peer": peer, "event_error": str(exc)})
    out = {"local": local, "mismatches": mismatches}
    if args.events:
        out["events"] = event_report
    text = json.dumps(out, ensure_ascii=False)
    print(text)
    if mismatches:
        hook = os.environ.get("SASES_HIVE_ALERT_WEBHOOK", "").strip()
        if hook:
            try:
                import urllib.request
                req = urllib.request.Request(hook, data=text.encode(), method="POST",
                                             headers={"Content-Type": "application/json"})
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                opener.open(req, timeout=8).read()
            except Exception as exc:
                print("[hive-compare] alert webhook failed: " + str(exc))
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
