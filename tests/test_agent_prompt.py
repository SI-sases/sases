import sqlite3

import core.db as db
from core.services import agent_prompt


def _setup(path):
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE prompt_versions(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, version INTEGER, content TEXT,
      reason TEXT, status TEXT, created_at TEXT);
    CREATE TABLE agent_experiments(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, task_type TEXT,
      control_prompt TEXT, candidate_prompt TEXT, status TEXT DEFAULT 'running', created_at TEXT, stopped_at TEXT,
      promoted_at TEXT, approved_by TEXT, prompt_version_id INTEGER);
    CREATE TABLE agent_experiment_runs(id INTEGER PRIMARY KEY AUTOINCREMENT, experiment_id INTEGER, arm TEXT,
      run_id INTEGER, success INTEGER, score INTEGER, tokens INTEGER, duration_ms INTEGER, created_at TEXT);
    INSERT INTO prompt_versions(role,version,content,status) VALUES('coder',1,'BASE','active');
    INSERT INTO agent_experiments(role,task_type,control_prompt,candidate_prompt,status)
      VALUES('coder','agent_loop','old','NEW','running');
    """)
    c.commit(); c.close()


def test_suffix_has_role_prompt(tmp_path, monkeypatch):
    path = str(tmp_path / "p.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    r = agent_prompt.suffix_for("coder", "agent_loop", "subject-1")
    assert "BASE" in r["suffix"]
    if r["arm"] == "candidate":
        assert "NEW" in r["suffix"]
    else:
        assert "NEW" not in r["suffix"]
