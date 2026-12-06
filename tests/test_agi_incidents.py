import json
import sqlite3

from agi import agents, incidents, repair, supervisor


def test_incident_lifecycle_and_supervisor_diagnose(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    aid = agents.spawn(conn, "local", {"steps": [{"tool": "fs.list"}]}, "sub", "", 60)
    agents.finish(conn, aid, "failed", {"ok": False, "error": "selector: button not found"})
    iid = incidents.create(conn, aid, "local", "publish", "selector: button not found", "trace1")
    assert incidents.list_open(conn)[0]["failure_type"] == "selector"
    conn.close()
    out = supervisor.run_once(str(tmp_path / "agi.db"))
    assert out["processed"] == 1
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    row = conn.execute("SELECT status,failure_type,repair_plan FROM agi_incidents WHERE id=?", (iid,)).fetchone()
    assert row[0] == "repairing"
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


def test_repair_verify_resolves_done_agent(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    aid = agents.spawn(conn, "local", {"steps": [{"tool": "fs.list"}]}, "sub", "", 60)
    agents.finish(conn, aid, "failed", {"ok": False, "error": "selector"})
    iid = incidents.create(conn, aid, "local", "publish", "selector")
    conn.close()
    supervisor.run_once(str(tmp_path / "agi.db"))
    supervisor.run_once(str(tmp_path / "agi.db"))
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    agents.finish(conn, aid, "done", {"ok": True})
    conn.close()
    supervisor.run_once(str(tmp_path / "agi.db"))
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    assert conn.execute("SELECT status FROM agi_incidents WHERE id=?", (iid,)).fetchone()[0] == "resolved"
    conn.close()


def test_loop_failure_is_classified_and_not_requeued(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    step = {"tool": "fs.read", "args": {"path": "README.md"}}
    aid = agents.spawn(conn, "local", {"steps": [step, step, step]}, "sub", "", 60)
    agents.finish(conn, aid, "failed", {"ok": False, "error": "duplicate_action_suppressed"})
    iid = incidents.create(conn, aid, "local", "loop", "duplicate_action_suppressed")
    conn.close()
    supervisor.run_once(str(tmp_path / "agi.db"))
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    row = conn.execute("SELECT failure_type,status,repair_plan FROM agi_incidents WHERE id=?", (iid,)).fetchone()
    assert row[0] == "loop"
    assert row[1] == "repairing"
    assert "change_strategy" in row[2]
    conn.close()


def test_stalled_agent_creates_incident(tmp_path):
    import time
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    aid = agents.spawn(conn, "local", {"steps": [{"tool": "fs.list"}]}, "sub", "", 60)
    conn.execute("UPDATE agi_agents SET status='active',last_seen=? WHERE agent_id=?",
                 (int(time.time()) - 600, aid))
    conn.commit(); conn.close()
    out = supervisor.run_once(str(tmp_path / "agi.db"))
    assert out["failure_type"] == "stalled"
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    assert conn.execute("SELECT failure_type FROM agi_incidents WHERE agent_id=?", (aid,)).fetchone()[0] == "stalled"
    conn.close()


def test_supervisor_consumes_active_loop_signals(tmp_path):
    from agi import agent_trace
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    step = {"tool": "fs.read", "args": {"path": "README.md"}}
    aid = agents.spawn(conn, "local", {"steps": [step, step, step]}, "sub", "", 60)
    for seq in range(1, 4):
        agent_trace.add(conn, aid, seq, "step", "fs.read", {"path": "README.md"},
                        {"ok": True}, "same", "state", f"p{seq}")
    conn.close()
    out = supervisor.run_once(str(tmp_path / "agi.db"))
    assert out["failure_type"] == "loop"
    assert out["source"] == "signals"


def test_supervisor_consumes_state_stall(tmp_path):
    from agi import agent_trace
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    aid = agents.spawn(conn, "local", {"steps": [{"tool": "fs.list"}]}, "sub", "", 60)
    for seq in range(1, 5):
        agent_trace.add(conn, aid, seq, "step", "fs.list", {"path": str(seq)},
                        {"ok": True}, f"a{seq}", "same-state", f"p{seq}")
    conn.close()
    out = supervisor.run_once(str(tmp_path / "agi.db"))
    assert out["failure_type"] == "loop"
    assert out["source"] == "signals"


def test_supervisor_consumes_no_progress(tmp_path):
    from agi import agent_trace
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    aid = agents.spawn(conn, "local", {"steps": [{"tool": "fs.list"}]}, "sub", "", 60)
    for seq in range(1, 11):
        agent_trace.add(conn, aid, seq, "step", "fs.list", {"path": str(seq)},
                        {"ok": True}, f"a{seq}", f"s{seq}", "same-progress")
    conn.close()
    out = supervisor.run_once(str(tmp_path / "agi.db"))
    assert out["failure_type"] == "loop"


def test_repair_change_target_from_snapshot(tmp_path):
    from agi import agent_trace, repair
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    steps = [{"tool": "browser.snapshot", "args": {}},
             {"tool": "browser.act", "args": {"action": "click", "target": {"text": "Publish"}}}]
    aid = agents.spawn(conn, "local", {"steps": steps}, "sub", "", 60)
    agent_trace.add(conn, aid, 1, "step", "browser.snapshot", {},
                    {"ok": True, "elements": [{"role": "button", "name": "Publish", "text": "Publish"}]})
    agent_trace.add(conn, aid, 2, "step", "browser.act",
                    {"action": "click", "target": {"text": "Publish"}}, {"ok": False})
    iid = incidents.create(conn, aid, "local", "publish", "selector: not found")
    incident = incidents.get(conn, iid)
    out = repair.apply(conn, incident)
    assert out["action"] == "change_target"
    row = agents.get_agent(conn, aid)
    assert row["status"] == "queued"
    assert "button" in row["task_json"]
    conn.close()


def test_rollback_requires_grant_and_restores_task(tmp_path):
    from agi import repair, repair_grants
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    steps = [{"tool": "fs.list"}]
    aid = agents.spawn(conn, "local", {"steps": steps}, "sub", "", 60)
    incident_id = incidents.create(conn, aid, "local", "p", "tool_bug")
    incident = incidents.get(conn, incident_id)
    repair._save_baseline(conn, incident_id, agents.get_agent(conn, aid))
    conn.execute("UPDATE agi_agents SET task_json=? WHERE agent_id=?", ('{"steps":[]}', aid))
    conn.commit()
    waiting = repair.rollback(conn, incident)
    assert waiting["action"] == "waiting_approval"
    repair_grants.issue(conn, incident_id, "rollback", 60)
    out = repair.rollback(conn, incident)
    assert out["action"] == "rollback"
    assert "fs.list" in agents.get_agent(conn, aid)["task_json"]
    conn.close()


def test_one_open_incident_per_agent(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    a = incidents.create(conn, "same", "local", "p", "selector")
    b = incidents.create(conn, "same", "local", "p", "selector")
    assert a == b
    conn.close()


def test_loop_with_no_duplicate_steps_drops_last_step(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    steps = [{"tool": "browser.open", "args": {"url": "https://a"}},
             {"tool": "browser.click", "args": {"target": {"text": "next"}}}]
    aid = agents.spawn(conn, "local", {"steps": steps}, "sub", "", 60)
    iid = incidents.create(conn, aid, "local", "loop", "duplicate_action_suppressed")
    out = repair.apply(conn, incidents.get(conn, iid))
    assert out["action"] == "change_strategy"
    task = json.loads(agents.get_agent(conn, aid)["task_json"])
    assert len(task["steps"]) == 1
    conn.close()


def test_retry_writes_sub_ledger(tmp_path):
    from agi import retry_ledger
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    aid = agents.spawn(conn, "local", {"steps": [{"tool": "fs.read", "args": {}}]}, "sub", "", 60)
    agents.finish(conn, aid, "failed", {"ok": False, "error": "selector: not found"})
    iid = incidents.create(conn, aid, "local", "selector", "selector not found")
    out = repair.apply(conn, incidents.get(conn, iid))
    assert out["ok"] is True
    rows = retry_ledger.list_for(conn, iid)
    assert rows and rows[0]["level"] == "sub"
    conn.close()
