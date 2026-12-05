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


def main() -> int:
    import os
    if os.environ.get("SASES_CROSS_TRANSFER_AUTO_REFUND", "").lower() not in ("1", "true", "yes"):
        print({"refunded": 0, "skipped": "auto refund disabled"})
        return 0
    cutoff = (datetime.now() - timedelta(minutes=10)).isoformat()
    with db_cursor() as cur:
        cur.execute("SELECT tx_id FROM cross_node_transfers WHERE status='pending' AND created_at < ?", (cutoff,))
        ids = [r["tx_id"] for r in cur.fetchall()]
    for tx_id in ids:
        xt.refund(tx_id)
    print({"refunded": len(ids)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
