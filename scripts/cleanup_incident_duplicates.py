"""Collapse duplicate open/escalated incidents per agent.

Keeps the newest non-resolved incident per agent and marks older duplicates as
`duplicate`, without touching escalations.  Dry-run unless --apply is passed.
"""
from __future__ import annotations

import argparse
import sqlite3
import time
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    path = Path(args.db)
    if not path.exists():
        raise SystemExit(f"db not found: {path}")
    conn = sqlite3.connect(str(path))
    rows = conn.execute(
        "SELECT agent_id,id FROM agi_incidents WHERE status != 'resolved' ORDER BY agent_id,id DESC"
    ).fetchall()
    seen: set[str] = set()
    duplicates: list[int] = []
    for agent_id, incident_id in rows:
        if agent_id in seen:
            duplicates.append(int(incident_id))
        else:
            seen.add(agent_id)
    print({"agents": len(seen), "duplicates": len(duplicates), "apply": args.apply})
    if args.apply and duplicates:
        now = int(time.time())
        for start in range(0, len(duplicates), 500):
            chunk = duplicates[start:start + 500]
            marks = ",".join("?" for _ in chunk)
            conn.execute(
                f"UPDATE agi_incidents SET status='duplicate',closed_at=?,updated_at=? "
                f"WHERE id IN ({marks})", [now, now, *chunk])
        conn.commit()
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
