"""Backfill safety_memory embeddings. Dry-run by default."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.services import memory_service


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-id", type=int, default=None)
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.apply:
        from core.db import db_cursor
        with db_cursor() as cur:
            if args.user_id is None:
                cur.execute("SELECT COUNT(*) AS c FROM safety_memory WHERE embedding IS NULL")
            else:
                cur.execute("SELECT COUNT(*) AS c FROM safety_memory WHERE embedding IS NULL AND user_id=?",
                            (args.user_id,))
            row = cur.fetchone()
        print({"pending": int(row["c"] or 0), "apply": False})
        return 0
    print({"backfilled": memory_service.backfill_embeddings(args.user_id, args.limit), "apply": True})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
