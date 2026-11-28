import sqlite3

from agi import incidents, supervisor


def test_incident_lifecycle_and_supervisor_diagnose(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    iid = incidents.create(conn, "a1", "local", "publish", "selector: button not found", "trace1")
    assert incidents.list_open(conn)[0]["failure_type"] == "selector"
    conn.close()
    out = supervisor.run_once(str(tmp_path / "agi.db"))
    assert out["processed"] == 1
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    row = conn.execute("SELECT status,failure_type,repair_plan FROM agi_incidents WHERE id=?", (iid,)).fetchone()
    assert row[0] == "diagnosed"
    assert row[1] == "selector"
    assert "change_target" in row[2]
    conn.close()


def test_login_is_escalated(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    iid = incidents.create(conn, "a1", "local", "login", "401 unauthorized")
    conn.close()
    supervisor.run_once(str(tmp_path / "agi.db"))
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    assert conn.execute("SELECT status FROM agi_incidents WHERE id=?", (iid,)).fetchone()[0] == "escalated"
    conn.close()
