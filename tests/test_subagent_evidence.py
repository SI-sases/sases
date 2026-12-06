import sqlite3

import core.db as db
from core.services import subagent_report_service as svc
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


def test_subagent_report_writes_evidence(tmp_path, monkeypatch):
    path = str(tmp_path / "s.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    monkeypatch.setenv("SASES_AGI_TOKEN", "")
    svc.report(parent_run_id="1", subagent_run_id="c1", agent_id="coder",
               status="completed", summary="done")
    rows = store.list_evidence()
    assert rows[0]["role"] == "coder"
    assert rows[0]["task_type"] == "subagent"
    assert rows[0]["success"] is True
