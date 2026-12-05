"""Reconcile credit ledger projections and write a machine-readable report."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.services.credit_ledger_service import reconcile_all


def main() -> int:
    result = reconcile_all()
    payload = {
        "checked_at": datetime.now().isoformat(),
        "users": result["users"],
        "groups": result["groups"],
        "drift": len(result["users"]) + len(result["groups"]),
    }
    out = Path(os.environ.get("SASES_RECONCILE_OUT", "data/credit_reconcile.json"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"drift": payload["drift"], "out": str(out)}, ensure_ascii=False))
    return 1 if payload["drift"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
