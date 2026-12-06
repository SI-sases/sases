"""Create a community DB copy without credit tables.

Usage:
  python scripts/init_community_db.py --source users.db --dest data/community/users.db

This never modifies the source database.
"""
import argparse
import shutil
import sqlite3
from pathlib import Path

CREDIT_TABLES = [
    "credit_accounts",
    "credit_anchors",
    "credit_ledger",
    "credit_pool",
    "group_credit_log",
    "group_red_packet_claims",
    "group_red_packets",
    "group_stakes",
    "market_orders",
    "source_credit_ledger",
    "source_credit_state",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="users.db")
    ap.add_argument("--dest", default="data/community/users.db")
    args = ap.parse_args()
    src = Path(args.source)
    dst = Path(args.dest)
    if not src.exists():
        raise SystemExit("source missing: " + str(src))
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    c = sqlite3.connect(dst)
    c.execute("PRAGMA foreign_keys=OFF")
    for table in CREDIT_TABLES:
        c.execute("DROP TABLE IF EXISTS " + table)
    try:
        c.execute("UPDATE users SET credits=0 WHERE credits IS NOT NULL")
    except Exception:
        pass
    try:
        c.execute("UPDATE groups SET credits=0, staked_credits=0 WHERE credits IS NOT NULL")
    except Exception:
        pass
    c.commit()
    ok = c.execute("PRAGMA integrity_check").fetchone()[0]
    remaining = [r[0] for r in c.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND (name LIKE '%credit%' OR name LIKE '%red_packet%' OR name LIKE '%stake%')"
    )]
    c.close()
    print("dest=" + str(dst))
    print("integrity=" + str(ok))
    print("remaining_credit_tables=" + str(remaining))
    if ok != "ok" or remaining:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
