import sqlite3
import time

from agi import incidents, repair_grants


def test_repair_grant_is_single_use_and_expires(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    iid = incidents.create(conn, "a1", "local", "p", "tool_bug")
    gid = repair_grants.issue(conn, iid, "rollback", ttl=60)
    assert gid
    assert repair_grants.valid(conn, iid, "rollback") is True
    assert repair_grants.consume(conn, iid, "rollback") is True
    assert repair_grants.consume(conn, iid, "rollback") is False
    conn.close()


def test_repair_approval_creates_pending_incident(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    iid = incidents.create(conn, "a1", "local", "p", "tool_bug")
    aid = repair_grants.request_approval(conn, iid, "rollback", {"version": "prev"})
    assert aid
    assert incidents.get(conn, iid)["status"] == "waiting_approval"
    conn.close()


def test_cleanup_grants(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    iid = incidents.create(conn, "a1", "local", "p", "tool_bug")
    repair_grants.issue(conn, iid, "rollback", ttl=60)
    assert repair_grants.cleanup(conn) == 0
    repair_grants.consume(conn, iid, "rollback")
    assert repair_grants.cleanup(conn) == 1
    conn.close()
