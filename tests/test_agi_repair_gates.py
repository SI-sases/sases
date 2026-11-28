import sqlite3

from agi import incidents, repair_grants


def test_platform_post_requires_publish_grant(monkeypatch, tmp_path):
    from agi import tools
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    iid = incidents.create(conn, "a1", "local", "p", "tool_bug")
    conn.close()
    monkeypatch.setenv("SASES_AGI_DB", str(tmp_path / "agi.db"))
    calls = []
    monkeypatch.setattr(tools, "_browser", lambda args, action: calls.append(action) or {"ok": True})
    reg = tools.build_default_registry()
    denied = reg.invoke("main", "platform.post", {"platform": "reddit", "incident_id": iid})
    assert denied["error"] == "repair_approval_required"
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    repair_grants.issue(conn, iid, "publish", 60)
    conn.close()
    ok = reg.invoke("main", "platform.post", {"platform": "reddit", "incident_id": iid})
    assert ok["ok"] is True and calls == ["reddit_post"]
