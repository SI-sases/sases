import sqlite3

from agi import backlog, scheduler


def test_backlog_priority_and_skip(tmp_path, monkeypatch):
    db = str(tmp_path / "agi.db")
    conn = sqlite3.connect(db)
    low = backlog.add(conn, "low", [{"tool": "fs.list"}], priority=1)
    high = backlog.add(conn, "high", [{"tool": "fs.list"}], priority=9)
    missing = backlog.add(conn, "missing", [{"tool": "fs.list"}], requires_account=True)
    private = backlog.add(conn, "private", [{"tool": "fs.list"}], privacy_level="secret")
    conn.close()
    monkeypatch.setattr(scheduler, "_spawn", lambda task: "agent_" + str(task["id"]))
    out = scheduler.run_once(db)
    assert out["spawned"] == [high, low]
    conn = sqlite3.connect(db)
    assert backlog.get(conn, missing)["status"] == "skipped"
    assert backlog.get(conn, private)["status"] == "skipped"
    assert backlog.get(conn, high)["status"] == "running"
    conn.close()


def test_scheduler_reaps_done_agent(tmp_path, monkeypatch):
    db = str(tmp_path / "agi.db")
    conn = sqlite3.connect(db)
    tid = backlog.add(conn, "x", [{"tool": "fs.list"}])
    backlog.set_status(conn, tid, "running", agent_id="a1")
    conn.close()
    monkeypatch.setattr(scheduler, "_agent", lambda aid: {"status": "done"})
    scheduler.run_once(db)
    conn = sqlite3.connect(db)
    assert backlog.get(conn, tid)["status"] == "done"
    conn.close()


def test_scheduler_parks_and_resumes_approval(tmp_path, monkeypatch):
    db = str(tmp_path / "agi.db")
    conn = sqlite3.connect(db)
    tid = backlog.add(conn, "needs approval", [{"tool": "fs.list"}], requires_approval=True)
    conn.close()
    monkeypatch.setattr(scheduler, "_spawn", lambda task: "agent_ok")
    scheduler.run_once(db)
    conn = sqlite3.connect(db)
    row = backlog.get(conn, tid)
    assert row["status"] == "waiting_approval"
    aid = row["approval_id"]
    from agi import approvals
    assert approvals.decide(conn, aid, "allow")
    conn.close()
    scheduler.run_once(db)
    conn = sqlite3.connect(db)
    assert backlog.get(conn, tid)["status"] == "running"
    conn.close()


def test_high_risk_backlog_gets_incident_and_grant(tmp_path, monkeypatch):
    import json
    from agi import approvals, repair_grants
    db = str(tmp_path / "agi.db")
    conn = sqlite3.connect(db)
    tid = backlog.add(conn, "publish", [{"tool": "platform.post", "args": {"platform": "reddit"}}],
                      requires_approval=True, grant_action="publish")
    conn.close()
    monkeypatch.setattr(scheduler, "_spawn", lambda task: "agent_ok")
    scheduler.run_once(db)
    conn = sqlite3.connect(db)
    row = backlog.get(conn, tid)
    assert approvals.decide(conn, row["approval_id"], "allow")
    conn.close()
    scheduler.run_once(db)
    conn = sqlite3.connect(db)
    row = backlog.get(conn, tid)
    steps = json.loads(row["steps_json"])
    assert steps[0]["args"]["incident_id"] > 0
    assert repair_grants.valid(conn, steps[0]["args"]["incident_id"], "publish")
    conn.close()
