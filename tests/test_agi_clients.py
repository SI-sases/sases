import sqlite3

from agi import clients, feedback


def test_enroll_and_heartbeat(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    code = clients.create_enrollment(conn, "tenant-a")
    result = clients.enroll(conn, code, "client-1", "node-1", "1.0.0")
    assert result["ok"] and result["tenant_id"] == "tenant-a"
    token = result["client_token"]
    assert clients.verify(conn, token)["client_id"] == "client-1"
    assert clients.heartbeat(conn, token, "1.0.1")["ok"] is True
    assert clients.enroll(conn, code, "client-2")["ok"] is False
    conn.close()


def test_feedback_keeps_client_scope(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    fid = feedback.report(conn, "node-1", "boom", "high", "c:1", "client-1", "tenant-a")
    row = conn.execute("SELECT client_id,tenant_id FROM agi_feedback_outbox WHERE id=?", (fid,)).fetchone()
    assert row == ("client-1", "tenant-a")
    conn.close()
