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


def test_relay_dedupe(tmp_path):
    from agi import relay
    conn = sqlite3.connect(str(tmp_path / "relay.db"))
    body = {"correlation_id": "relay:1", "message": "x"}
    assert relay.submit(conn, body)["ok"] is True
    assert relay.submit(conn, body).get("duplicate") is True
    conn.close()


def test_client_rate_limit(tmp_path):
    from agi import clients
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    code = clients.create_enrollment(conn, "t")
    clients.enroll(conn, code, "c", "n")
    for _ in range(3):
        clients.audit(conn, "c", "t", "report")
    assert clients.allow_report(conn, "c", limit=3) is False
    conn.close()


def test_rotate_token(tmp_path):
    from agi import clients
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    code = clients.create_enrollment(conn, "t")
    token = clients.enroll(conn, code, "c", "n")["client_token"]
    rotated = clients.rotate(conn, token)
    assert rotated["ok"] is True
    assert clients.verify(conn, token) is None
    assert clients.verify(conn, rotated["client_token"])["client_id"] == "c"
    conn.close()


def test_audit_log_has_actions(tmp_path):
    from agi import clients
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    code = clients.create_enrollment(conn, "t")
    clients.enroll(conn, code, "c", "n")
    assert any(item["action"] == "enroll" for item in clients.audit_log(conn, "c"))
    conn.close()


def test_client_command_queue(tmp_path):
    from agi import client_commands
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    cid = client_commands.create(conn, "c", "status")
    assert client_commands.pending(conn, "c")[0]["id"] == cid
    assert client_commands.finish(conn, cid, {"ok": True}) is True
    assert client_commands.pending(conn, "c") == []
    conn.close()


def test_expired_client_token(tmp_path):
    from agi import clients
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    code = clients.create_enrollment(conn, "t")
    token = clients.enroll(conn, code, "c", "n")["client_token"]
    conn.execute("UPDATE agi_clients SET expires_at=1 WHERE client_id='c'")
    conn.commit()
    assert clients.verify(conn, token) is None
    conn.close()
