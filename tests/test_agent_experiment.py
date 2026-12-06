import sqlite3

import core.db as db
from core.services import agent_experiment_service as ex


def _setup(path):
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE agent_experiments(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, task_type TEXT,
      control_prompt TEXT, candidate_prompt TEXT, status TEXT DEFAULT 'running', created_at TEXT, stopped_at TEXT,
      promoted_at TEXT, approved_by TEXT, prompt_version_id INTEGER);
    CREATE TABLE prompt_versions(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, version INTEGER, content TEXT,
      reason TEXT, status TEXT, created_at TEXT);
    CREATE TABLE agent_experiment_audit(id INTEGER PRIMARY KEY AUTOINCREMENT, experiment_id INTEGER, action TEXT,
      approved_by TEXT, detail TEXT, created_at TEXT);
    CREATE TABLE agent_experiment_runs(id INTEGER PRIMARY KEY AUTOINCREMENT, experiment_id INTEGER, arm TEXT,
      run_id INTEGER, success INTEGER, score INTEGER, tokens INTEGER, duration_ms INTEGER, created_at TEXT);
    """)
    c.commit(); c.close()


def test_experiment_flow(tmp_path, monkeypatch):
    path = str(tmp_path / "x.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    eid = ex.create_experiment("coder", "bugfix", "old", "new")
    assert ex.choose_arm(eid, "user:1") in ("control", "candidate")
    assert ex.choose_arm(eid, "user:1") == ex.choose_arm(eid, "user:1")
    for i in range(30):
        ex.record_run(eid, "control", i, i % 2 == 0, 80, tokens=100)
        ex.record_run(eid, "candidate", i + 100, True, 90, tokens=100)
    rep = ex.report(eid)
    assert {r["arm"] for r in rep} == {"control", "candidate"}
    assert ex.verdict(eid)["decision"] == "promote_candidate"
    assert ex.stop_experiment(eid) is True
    assert ex.list_experiments("stopped")[0]["id"] == eid


def test_promote_and_rollback(tmp_path, monkeypatch):
    path = str(tmp_path / "p.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    eid = ex.create_experiment("coder", "bugfix", "old", "new")
    for i in range(30):
        ex.record_run(eid, "control", i, i % 2 == 0, 80)
        ex.record_run(eid, "candidate", i + 100, True, 90)
    assert ex.promote(eid, "")["ok"] is False
    r = ex.promote(eid, "admin")
    assert r["ok"] is True
    from core.services import prompt_registry
    assert prompt_registry.active("coder")["content"] == "new"
    assert ex.rollback(eid, "admin")["ok"] is True
    c = sqlite3.connect(path)
    actions = [r[0] for r in c.execute("SELECT action FROM agent_experiment_audit WHERE experiment_id=? ORDER BY id", (eid,))]
    c.close()
    assert actions == ["promote", "rollback"]


def test_assign_stable(tmp_path, monkeypatch):
    path = str(tmp_path / "a.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    eid = ex.create_experiment("coder", "bugfix", "old", "new")
    a = ex.assign("coder", "bugfix", "user:1")
    b = ex.assign("coder", "bugfix", "user:1")
    assert a["experiment_id"] == eid
    assert a["arm"] == b["arm"]
    assert ex.assign("coder", "other", "user:1")["experiment_id"] is None


def test_evaluate_all_hold(tmp_path, monkeypatch):
    path = str(tmp_path / "e.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    eid = ex.create_experiment("coder", "bugfix", "old", "new")
    out = ex.evaluate_all()
    assert out[0]["experiment_id"] == eid
    assert out[0]["verdict"]["decision"] == "hold"
