import sqlite3

from agi import agents, incidents, monitor


def test_failed_agent_does_not_storm_incidents(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    aid = agents.spawn(conn, "local", {"goal": "g"}, name="g", goal="g")
    agents.finish(conn, aid, "failed", {"ok": False, "error": "selector"})
    monitor.scan(conn)
    monitor.scan(conn)
    count = conn.execute("SELECT COUNT(*) FROM agi_incidents WHERE agent_id=?", (aid,)).fetchone()[0]
    assert count == 1
    conn.close()
