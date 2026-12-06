import sqlite3

import core.db as db
from core.services.agent_evidence import build_evidence
from core.services import agent_evidence_store as store


def _setup(path):
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE agent_evidence(id INTEGER PRIMARY KEY AUTOINCREMENT, schema_version INTEGER, child_run_id TEXT,
      run_id INTEGER, role TEXT, task_type TEXT, status TEXT, success INTEGER, duration_ms INTEGER,
      tool_calls INTEGER, tool_errors INTEGER, tokens INTEGER, artifacts TEXT, failure_type TEXT,
      summary TEXT, root_cause TEXT, score INTEGER, created_at TEXT);
    """)
    c.commit(); c.close()


def test_save_list_report(tmp_path, monkeypatch):
    path = str(tmp_path / "ev.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    ok = build_evidence(child_run_id="1", role="coder", task_type="bugfix",
                        status="done", success=True, tool_calls=2, artifacts=["a"])
    bad = build_evidence(child_run_id="2", role="coder", task_type="bugfix",
                         status="failed", success=False, failure_type="timeout")
    store.save(ok, run_id=9)
    store.save(bad, run_id=9)
    rows = store.list_evidence()
    assert len(rows) == 2
    assert rows[0]["success"] is False
    rep = store.report()
    assert rep[0]["count"] == 2
    assert rep[0]["success_rate"] == 0.5
    assert rep[0]["failures"]["timeout"] == 1


def test_save_run(tmp_path, monkeypatch):
    path = str(tmp_path / "run.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    store.save_run({"id": 7, "supervisor_id": "coder", "task_type": "bugfix",
                    "status": "completed", "goal": "fix it", "budget_tokens": 100})
    rows = store.list_evidence()
    assert rows[0]["role"] == "coder"
    assert rows[0]["success"] is True
    assert rows[0]["task_type"] == "bugfix"
