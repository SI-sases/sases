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


def test_eval_gate_and_canary(tmp_path, monkeypatch):
    from core.services import prompt_registry, eval_service
    c=sqlite3.connect(str(tmp_path / "e.db"))
    c.executescript("""
    CREATE TABLE prompt_versions(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, version INTEGER, content TEXT,
      reason TEXT, status TEXT, created_at TEXT);
    CREATE TABLE eval_runs(id INTEGER PRIMARY KEY AUTOINCREMENT, prompt_version_id INTEGER, passed INTEGER,
      failed INTEGER, details TEXT, created_at TEXT);
    """)
    c.commit(); c.close()
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "e.db"))
    d=prompt_registry.create_draft("log_analyst","new prompt","test")
    assert prompt_registry.canary(d["id"]) is False
    eval_service.record(d["id"],9,1,"ok")
    assert prompt_registry.canary(d["id"]) is True
    assert prompt_registry.active_or_canary("log_analyst")["content"]=="new prompt"


def test_eval_cases_crud(tmp_path, monkeypatch):
    from core.services import eval_service
    c=sqlite3.connect(str(tmp_path / "c.db")); c.executescript("""
    CREATE TABLE eval_cases(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, input TEXT, expected TEXT,
      acceptance TEXT, active INTEGER DEFAULT 1, created_at TEXT);
    """); c.commit(); c.close()
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "c.db"))
    cid=eval_service.create_case("log_analyst","log","line 4","must contain")
    rows=eval_service.list_cases("log_analyst")
    assert rows[0]["id"]==cid and rows[0]["expected"]=="line 4"


def test_canary_stats_rollback(tmp_path, monkeypatch):
    from core.services import prompt_registry
    c=sqlite3.connect(str(tmp_path / "s.db"))
    c.executescript("""
    CREATE TABLE prompt_versions(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, version INTEGER, content TEXT,
      reason TEXT, status TEXT, created_at TEXT);
    CREATE TABLE prompt_canary_stats(prompt_version_id INTEGER PRIMARY KEY, ok INTEGER, failed INTEGER, updated_at TEXT);
    """)
    c.commit(); c.close()
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "s.db"))
    d=prompt_registry.create_draft("log_analyst","new","x")
    prompt_registry.activate(d["id"])
    with sqlite3.connect(str(tmp_path / "s.db")) as cc:
        cc.execute("UPDATE prompt_versions SET status='canary' WHERE id=?", (d["id"],))
    for _ in range(16):
        prompt_registry.record_result(d["id"], False, min_runs=10, max_fail_rate=0.2)
    assert prompt_registry.active("log_analyst") is None
