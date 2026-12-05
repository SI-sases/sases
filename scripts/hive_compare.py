"""Compare ledger totals with Hive peers."""
from __future__ import annotations

import json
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


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--peer", action="append", default=[])
    args = parser.parse_args()
    local = ledger_totals().get("totals", {})
    peers = args.peer or list(config.HIVE_PEERS or [])
    mismatches = []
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
    print(json.dumps({"local": local, "mismatches": mismatches}, ensure_ascii=False))
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
