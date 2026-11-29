import sqlite3

from agi import agents, feedback, incidents, retry_ledger, supervisor


def _failed(db, error):
    conn = sqlite3.connect(str(db))
    aid = agents.spawn(conn, "local", {"goal": "g"}, name="g", goal="g")
    agents.finish(conn, aid, "failed", {"ok": False, "error": error})
    iid = incidents.create(conn, aid, "local", "g", error)
    conn.close()
    return aid, iid


def test_selector_retry_writes_ledger(tmp_path):
    db = tmp_path / "agi.db"
    _, iid = _failed(db, "selector: not found")
    supervisor.run_once(str(db))
    conn = sqlite3.connect(str(db))
    rows = retry_ledger.list_for(conn, iid)
    assert rows and rows[0]["level"] == "sub"
    conn.close()


def test_login_escalation_publishes_feedback(tmp_path):
    db = tmp_path / "agi.db"
    _, iid = _failed(db, "login required")
    supervisor.run_once(str(db))
    conn = sqlite3.connect(str(db))
    data = feedback.summary(conn)
    assert data["escalated"] >= 1
    assert incidents.get(conn, iid)["status"] == "escalated"
    conn.close()


def test_login_feedback_reaches_dsh_pending(tmp_path):
    db = tmp_path / "agi.db"
    _failed(db, "login required")
    supervisor.run_once(str(db))
    conn = sqlite3.connect(str(db))
    items = feedback.pending(conn, "dsh")
    assert len(items) == 1
    feedback.ack(conn, [items[0]["id"]])
    assert feedback.pending(conn, "dsh") == []
    conn.close()
