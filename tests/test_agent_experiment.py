import sqlite3

import core.db as db
from core.services import agent_experiment_service as ex


def _setup(path):
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE agent_experiments(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, task_type TEXT,
      control_prompt TEXT, candidate_prompt TEXT, status TEXT DEFAULT 'running', created_at TEXT, stopped_at TEXT);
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
