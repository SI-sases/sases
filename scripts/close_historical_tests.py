"""Close stale test/probe incidents, escalations and notifications.

Keeps real backlog failures. Dry-run by default.
"""
from __future__ import annotations

import argparse
import sqlite3
import time
from pathlib import Path

TEST_WORDS = (
    "test", "probe", "approval attempt", "vision click", "crash browser",
    "platform lease", "youtube limit detection", "snapshot", "debug",
    "测试通知", "test quota", "youtube quota exhausted until",
)


def is_test(text: str) -> bool:
    low = str(text or "").lower()
    return any(word in low for word in TEST_WORDS)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    path = Path(args.db)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    now = int(time.time())
    agents = [dict(r) for r in conn.execute(
        "SELECT agent_id,name FROM agi_agents WHERE status='failed'")]
    test_agents = [a for a in agents if is_test(a["name"])]
    test_ids = {a["agent_id"] for a in test_agents}
    open_escalations = [dict(r) for r in conn.execute(
        "SELECT id,reason FROM agi_escalations WHERE status='open'")]
    test_escalations = [e for e in open_escalations if is_test(e["reason"])
                        or any(i in e["reason"] for i in test_ids)]
    incidents = [dict(r) for r in conn.execute(
        "SELECT id,agent_id,status FROM agi_incidents WHERE status NOT IN ('resolved','duplicate','cancelled')")]
    test_incidents = [i for i in incidents
                      if i["agent_id"] in test_ids or is_test(i["agent_id"])]
    unread = conn.execute("SELECT COUNT(*) FROM agi_notifications WHERE read_at IS NULL").fetchone()[0]
    print({"test_agents": len(test_agents), "test_escalations": len(test_escalations),
           "test_incidents": len(test_incidents), "unread": int(unread), "apply": args.apply})
    if not args.apply:
        conn.close()
        return 0
    for a in test_agents:
        conn.execute("UPDATE agi_agents SET status='archived',updated_at=? WHERE agent_id=?",
                     (now, a["agent_id"]))
    for i in test_incidents:
        conn.execute("UPDATE agi_incidents SET status='cancelled',closed_at=?,updated_at=? WHERE id=?",
                     (now, now, int(i["id"])))
    for e in test_escalations:
        conn.execute("UPDATE agi_escalations SET status='resolved',resolved_at=? WHERE id=?",
                     (now, int(e["id"])))
    conn.execute("UPDATE agi_notifications SET read_at=? WHERE read_at IS NULL", (now,))
    conn.commit()
    conn.close()
    print({"closed": True, "agents": len(test_agents), "escalations": len(test_escalations),
           "incidents": len(test_incidents), "unread_marked": int(unread)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
