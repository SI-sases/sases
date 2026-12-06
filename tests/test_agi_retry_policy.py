import sqlite3
import time

from agi import incidents, retry_ledger, retry_policy


def test_budget_and_high_risk():
    assert retry_policy.budget("selector") == (1, 2, 0)
    assert retry_policy.automatic_allowed({"failure_type": "login"}) is False
    assert retry_policy.automatic_allowed({"failure_type": "selector", "signal_json": "{}"}) is True
    assert retry_policy.automatic_allowed(
        {"failure_type": "selector", "signal_json": "{\"risk\": \"high\"}"}) is False


def test_ledger(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    retry_ledger.record(conn, 1, "main", "retry", 1, result="ok")
    rows = retry_ledger.list_for(conn, 1)
    assert rows and rows[0]["action"] == "retry"
    conn.close()


def test_circuit_open(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    incidents.ensure_schema(conn)
    now = int(time.time())
    for i in range(retry_policy.GLOBAL_FAILURES):
        conn.execute("INSERT INTO agi_incidents(agent_id,status,created_at,updated_at) VALUES(?,?,?,?)",
                     (f"a{i}", "open", now, now))
    conn.commit()
    assert retry_policy.circuit_open(conn) is True
    conn.close()


def test_agent_circuit(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    incidents.ensure_schema(conn)
    now = int(time.time())
    for status in ("open", "diagnosed", "escalated")[:retry_policy.AGENT_FAILURES]:
        conn.execute("INSERT INTO agi_incidents(agent_id,status,created_at,updated_at) VALUES(?,?,?,?)",
                     ("a1", status, now, now))
    conn.commit()
    assert retry_policy.agent_circuit_open(conn, "a1") is True
    conn.close()
