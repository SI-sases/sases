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


def test_feedback_outbox_idempotent_and_ack(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    aid = agents.spawn(conn, "local", {"goal": "g"}, name="g", goal="g")
    agents.finish(conn, aid, "failed", {"ok": False, "error": "selector"})
    iid = incidents.create(conn, aid, "local", "g", "selector")
    first = feedback.publish(conn, incident_id=iid)
    second = feedback.publish(conn, incident_id=iid)
    assert first == second
    items = feedback.pending(conn, "dsh")
    assert len(items) == 1
    feedback.ack(conn, [items[0]["id"]])
    assert feedback.pending(conn, "dsh") == []
    conn.close()


def test_node_report_enters_dsh_pending(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    fid = feedback.report(conn, "node-B", "node unhealthy", "critical", "node:node-B:health")
    assert fid
    assert feedback.report(conn, "node-B", "node unhealthy", "critical", "node:node-B:health") == fid
    items = feedback.pending(conn, "dsh")
    assert len(items) == 1 and items[0]["severity"] == "critical"
    conn.close()
