import sqlite3

from agi import agent_trace


def test_agent_trace_roundtrip(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    agent_trace.add(conn, "a1", 1, "step", "fs.read", {"path": "x"}, {"ok": True},
                    "ah", "sh", "ph")
    agent_trace.add(conn, "a1", 2, "step", "fs.grep", {"pattern": "y"}, {"ok": False})
    rows = agent_trace.list_for(conn, "a1")
    assert [r["seq"] for r in rows] == [1, 2]
    assert rows[0]["tool"] == "fs.read"
    assert rows[0]["action_hash"] == "ah"
    assert rows[0]["state_hash"] == "sh"
    conn.close()


def test_incident_links_existing_trace(tmp_path):
    from agi import agent_trace, incidents
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    agent_trace.add(conn, "a1", 1, "step", "fs.read", {}, {"ok": True}, "h", "s", "p")
    iid = incidents.create(conn, "a1", "local", "p", "selector")
    rows = agent_trace.list_for(conn, "a1")
    assert rows[0]["incident_id"] == iid
    conn.close()
