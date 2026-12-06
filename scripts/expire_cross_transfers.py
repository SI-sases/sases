"""Refund pending cross-node transfers after timeout."""
from __future__ import annotations
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.db import db_cursor
from core.services import cross_node_transfer_service as xt
from core import config


def _peer_applied(tx_id: str) -> bool | None:
    import json, os, urllib.request
    seen = False
    for peer in (config.HIVE_PEERS or []):
        try:
            req = urllib.request.Request(peer.rstrip("/") + "/hive/transfer-status?tx_id=" + tx_id)
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=5) as resp:
                seen = True
                if json.loads(resp.read().decode() or "{}").get("applied"):
                    return True
        except Exception:
            continue
    return False if seen else None


def main() -> int:
    import os
    cutoff = (datetime.now() - timedelta(minutes=30)).isoformat()
    with db_cursor() as cur:
        cur.execute("SELECT tx_id FROM cross_node_transfers WHERE status='pending' AND created_at < ?", (cutoff,))
        ids = [r["tx_id"] for r in cur.fetchall()]
    settled = 0
    refunded = 0
    for tx_id in ids:
        if _peer_applied(tx_id) is True:
            xt.ack(tx_id)
            settled += 1
        elif os.environ.get("SASES_CROSS_TRANSFER_AUTO_REFUND", "").lower() in ("1", "true", "yes"):
            if _peer_applied(tx_id) is False:
                xt.refund(tx_id)
                refunded += 1
    print({"settled": settled, "refunded": refunded})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
