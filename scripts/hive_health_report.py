"""Collect a periodic Hive health snapshot for soak observation."""
from __future__ import annotations
import json
import os
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import config
from core.db import db_cursor
from core.services import credit_ledger_service, hive_event_service


def _peer_version(peer: str):
    import urllib.request, json
    req = urllib.request.Request(peer.rstrip("/") + "/version", headers={"Accept": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=5) as resp:
        return json.loads(resp.read().decode() or "{}")


def _peer_summary(peer: str):
    req = urllib.request.Request(peer.rstrip("/") + "/hive/ledger/summary",
                                 headers={"Accept": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=5) as resp:
        return json.loads(resp.read().decode() or "{}").get("totals", {})


def main() -> int:
    stats = hive_event_service.stats()
    local = credit_ledger_service.ledger_totals().get("totals", {})
    try:
        with db_cursor() as cur:
            cur.execute("SELECT COUNT(*) AS c FROM cross_node_transfers WHERE status='pending'")
            pending_transfers = int(cur.fetchone()["c"] or 0)
    except Exception:
        pending_transfers = 0
    peers = []
    for peer in (config.HIVE_PEERS or []):
        try:
            remote = _peer_summary(peer)
            keys = set(local) | set(remote)
            diff = {k: {"local": local.get(k, 0), "remote": remote.get(k, 0)}
                    for k in keys
                    if abs(float(local.get(k, 0)) - float(remote.get(k, 0))) > 1e-6}
            ver = _peer_version(peer)
            peers.append({"peer": peer, "ok": not diff, "diff": diff,
                          "schema_version": ver.get("schema_version"),
                          "commit": ver.get("commit")})
        except Exception as exc:
            peers.append({"peer": peer, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
    snapshot = {"at": datetime.now().isoformat(), "node": config.HIVE_NODE_ID,
                "stats": stats, "pending_transfers": pending_transfers, "peers": peers}
    line = json.dumps(snapshot, ensure_ascii=False)
    print(line)
    log = ROOT / "data" / "hive_health.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    schemas = {p.get("schema_version") for p in peers if p.get("schema_version") is not None}
    bad = stats.get("dead_letters", 0) > 0 or any(not p.get("ok") for p in peers) or len(schemas) > 1
    if bad:
        hook = os.environ.get("SASES_HIVE_ALERT_WEBHOOK", "").strip()
        if hook:
            try:
                req = urllib.request.Request(hook, data=line.encode(), method="POST",
                                             headers={"Content-Type": "application/json"})
                urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=8).read()
            except Exception as exc:
                print("[hive-health] webhook failed: " + str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
