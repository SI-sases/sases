import sqlite3

import core.db as db
from core.services import agent_feedback_service as fb


def _setup(path):
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE agent_feedback(id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER, child_run_id INTEGER,
      role TEXT, failure_type TEXT, severity TEXT, evidence TEXT, root_cause TEXT, proposal TEXT,
      status TEXT DEFAULT 'open', created_at TEXT, updated_at TEXT);
    """)
    conn.commit(); conn.close()


def test_record_and_classify(tmp_path, monkeypatch):
    path = str(tmp_path / "fb.db"); monkeypatch.setattr(db, "DB_PATH", path); _setup(path)
    assert fb.classify("no such column: x") == "schema_mismatch"
    fid = fb.record(1, 2, "log_analyst", fb.classify("timeout"), "P1", {"line": 4}, "慢", "拆分")
    items = fb.list_items()
    assert items[0]["id"] == fid
    assert items[0]["failure_type"] == "timeout"
    assert fb.update_status(fid, "resolved")
    assert fb.list_items("resolved")[0]["id"] == fid


def test_prompt_registry_draft_activate(tmp_path, monkeypatch):
    from core.services import prompt_registry
    c=sqlite3.connect(str(tmp_path / "p.db"))
    c.executescript("""
    CREATE TABLE prompt_versions(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, version INTEGER, content TEXT,
      reason TEXT, status TEXT, created_at TEXT);
    """)
    c.commit(); c.close()
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "p.db"))
    d=prompt_registry.create_draft("log_analyst","new prompt","test")
    assert d["status"]=="draft"
    assert prompt_registry.activate(d["id"])
    assert prompt_registry.active("log_analyst")["content"]=="new prompt"
