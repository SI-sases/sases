import json
import sqlite3

from agi import agents, escalation, monitor


def test_monitor_classifies_platform_limit(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    conn.row_factory = sqlite3.Row
    aid = agents.spawn(conn, "local", {"goal": "youtube"}, name="youtube", goal="youtube")
    agents.finish(conn, aid, "failed", {"ok": False, "error": "upload limit reached"})
    created = monitor.scan(conn)
    assert created
    assert "platform_limit" in created[0]["reason"]
    assert monitor.scan(conn) == []
    assert len(escalation.list_open(conn)) == 1
    from agi import notifications
    assert notifications.list_after(conn, 0)[0]["message"].startswith("⚠️")
    conn.close()


def test_quota_recovery_requeues_agent(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    conn.row_factory = sqlite3.Row
    from agi import platform_quota
    platform_quota.record(conn, "youtube", "limit", hours=0)
    aid = agents.spawn(conn, "local", {"steps": [
        {"tool": "adapter.run", "args": {"adapter": "youtube"}}
    ]}, name="quota", goal="quota", status="quota_blocked")
    monitor.scan(conn)
    assert agents.get_agent(conn, aid)["status"] == "queued"
    conn.close()


def test_escalation_dedup_and_resolve(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    e1 = escalation.create_dedup(conn, "node-B", "critical event")
    e2 = escalation.create_dedup(conn, "node-B", "critical event")
    assert e1 == e2
    assert escalation.resolve_node_reason(conn, "node-B", "critical event") == 1
    assert escalation.list_open(conn) == []
    conn.close()


def test_failure_creates_incident_even_with_old_approval_escalation(tmp_path):
    from agi import incidents
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    conn.row_factory = sqlite3.Row
    aid = agents.spawn(conn, "local", {"goal": "g"}, name="g", goal="g")
    escalation.create(conn, "local", f"子智能体等待审批 `{aid}`", "medium")
    agents.finish(conn, aid, "failed", {"ok": False, "error": "platform_limit"})
    monitor.scan(conn)
    assert incidents.list_open(conn)
    reasons = [e["reason"] for e in escalation.list_open(conn)]
    assert any("子智能体失败" in r for r in reasons)
    conn.close()
