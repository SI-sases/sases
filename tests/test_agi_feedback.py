import sqlite3

from agi import agents, feedback, incidents


def test_feedback_groups_items(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    aid = agents.spawn(conn, "local", {"goal": "g"}, name="g", goal="g")
    agents.finish(conn, aid, "failed", {"ok": False, "error": "selector"})
    incidents.create(conn, aid, "local", "g", "selector")
    data = feedback.summary(conn)
    assert data["failed"] == 1
    assert "失败任务" in data["message"]
    conn.close()
