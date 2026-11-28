import sqlite3

from agi import incidents, local_worker
from agi.loop_guard import check_steps


def test_loop_event_contract():
    step = {"tool": "fs.read", "args": {"path": "README.md"}}
    event = check_steps([step, step, step])
    assert event["loop"] is True
    assert event["count"] == 3
    assert event["reason"] == "duplicate_action_suppressed"


def test_loop_incident_and_observability(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    iid = incidents.create(conn, "a1", "local", "probe", "duplicate_action_suppressed",
                           signal={"type": "action_repeat", "streak": 3})
    assert incidents.get(conn, iid)["failure_type"] == "loop"
    assert incidents.get(conn, iid)["signal_json"]
    assert incidents.list_all(conn)[0]["id"] == iid
    conn.close()


def test_incident_timeline_by_agent(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    iid = incidents.create(conn, "a1", "local", "probe", "selector")
    rows = incidents.list_for_agent(conn, "a1")
    assert rows[0]["id"] == iid
    assert incidents.list_for_agent(conn, "other") == []
    conn.close()


def test_incident_status_filter(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    iid = incidents.create(conn, "a1", "local", "probe", "selector")
    incidents.set_status(conn, iid, "resolved")
    assert incidents.list_by_status(conn, "resolved")[0]["id"] == iid
    assert incidents.list_open(conn) == []
    conn.close()
