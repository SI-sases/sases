import sqlite3
import time

from agi import agents, node_health


def test_offline_queued_is_blocked_and_restored(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    agents.ensure_schema(conn)
    aid = agents.spawn(conn, "local", {"goal": "g"}, name="g", goal="g", status="queued")
    assert node_health.park_offline_queued(conn) == 1
    assert agents.get_agent(conn, aid)["status"] == "blocked"
    assert node_health.local_online(conn) is False
    conn.execute("CREATE TABLE IF NOT EXISTS agi_local_heartbeat (node_id TEXT PRIMARY KEY,last_seen INTEGER,metrics_json TEXT)")
    conn.execute("INSERT OR REPLACE INTO agi_local_heartbeat VALUES('local',?,?)", (int(time.time()), "{}"))
    conn.commit()
    assert node_health.local_online(conn) is True
    assert node_health.restore_offline_queued(conn) == 1
    assert agents.get_agent(conn, aid)["status"] == "queued"
    conn.close()
