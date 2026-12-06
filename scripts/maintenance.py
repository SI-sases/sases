"""Unified SASES maintenance: offline queue, duplicates, retention.

Dry-run by default.  Use --apply --backup for a real run.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agi import node_health


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--offline-age", type=int, default=120)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup", action="store_true")
    args = parser.parse_args()
    path = Path(args.db)
    if not path.exists():
        raise SystemExit(f"db not found: {path}")
    if args.apply and args.backup:
        dst_path = path.with_name(path.name + ".pre-maintenance-" + time.strftime("%Y%m%d-%H%M%S"))
        src = sqlite3.connect(str(path))
        dst = sqlite3.connect(str(dst_path))
        with dst:
            src.backup(dst)
        src.close()
        dst.close()
        print({"backup": str(dst_path)})
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    now = int(time.time())
    cutoff = now - args.days * 86400
    result = {"apply": args.apply}
    result["offline_queued"] = node_health.park_offline_queued(conn, args.offline_age) if args.apply else 0

    rows = conn.execute(
        "SELECT agent_id,id FROM agi_incidents "
        "WHERE status NOT IN ('resolved','duplicate','cancelled','archived') "
        "ORDER BY agent_id,id DESC").fetchall()
    seen: set[str] = set()
    duplicate_incidents = []
    for row in rows:
        if row["agent_id"] in seen:
            duplicate_incidents.append(int(row["id"]))
        else:
            seen.add(row["agent_id"])
    result["duplicate_incidents"] = len(duplicate_incidents)

    esc_rows = conn.execute(
        "SELECT reason,id FROM agi_escalations WHERE status='open' "
        "ORDER BY reason,id DESC").fetchall()
    keep: set[str] = set()
    duplicate_escalations = []
    for row in esc_rows:
        if row["reason"] in keep:
            duplicate_escalations.append(int(row["id"]))
        else:
            keep.add(row["reason"])
    result["duplicate_escalations"] = len(duplicate_escalations)

    old_notifications = conn.execute(
        "SELECT COUNT(*) FROM agi_notifications WHERE read_at IS NULL AND created_at < ?",
        (cutoff,)).fetchone()[0]
    old_duplicate_incidents = conn.execute(
        "SELECT COUNT(*) FROM agi_incidents WHERE status='duplicate' AND updated_at < ?", (cutoff,)).fetchone()[0]
    old_duplicate_escalations = conn.execute(
        "SELECT COUNT(*) FROM agi_escalations WHERE status='duplicate' AND created_at < ?", (cutoff,)).fetchone()[0]
    old_cancelled = conn.execute(
        "SELECT COUNT(*) FROM agi_agents WHERE status='cancelled' AND updated_at < ?",
        (cutoff,)).fetchone()[0]
    result["old_duplicate_incidents"] = int(old_duplicate_incidents)
    result["old_duplicate_escalations"] = int(old_duplicate_escalations)
    result["old_notifications"] = int(old_notifications)
    result["old_cancelled_agents"] = int(old_cancelled)
    result["queued"] = int(conn.execute(
        "SELECT COUNT(*) FROM agi_agents WHERE status='queued'").fetchone()[0])

    if args.apply:
        for chunk_start in range(0, len(duplicate_incidents), 500):
            chunk = duplicate_incidents[chunk_start:chunk_start + 500]
            marks = ",".join("?" for _ in chunk)
            conn.execute(
                f"UPDATE agi_incidents SET status='duplicate',closed_at=?,updated_at=? "
                f"WHERE id IN ({marks})", [now, now, *chunk])
        for chunk_start in range(0, len(duplicate_escalations), 500):
            chunk = duplicate_escalations[chunk_start:chunk_start + 500]
            marks = ",".join("?" for _ in chunk)
            conn.execute(
                f"UPDATE agi_escalations SET status='duplicate',resolved_at=? "
                f"WHERE id IN ({marks})", [now, *chunk])
        conn.execute("UPDATE agi_incidents SET status='archived',updated_at=? "
                     "WHERE status='duplicate' AND updated_at < ?", (now, cutoff))
        conn.execute("UPDATE agi_escalations SET status='archived' "
                     "WHERE status='duplicate' AND created_at < ?", (cutoff,))
        conn.execute("UPDATE agi_notifications SET read_at=? "
                     "WHERE read_at IS NULL AND created_at < ?", (now, cutoff))
        conn.execute("UPDATE agi_agents SET status='archived',updated_at=? "
                     "WHERE status='cancelled' AND updated_at < ?", (now, cutoff))
        conn.commit()
    print(result)
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
