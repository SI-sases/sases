import sqlite3
import pytest

import core.db as db
from core.services import agent_runtime


def _setup(tmp_path, monkeypatch):
    path = str(tmp_path / "agents.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE conversations(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT,
      hidden INTEGER DEFAULT 0, is_subagent INTEGER DEFAULT 0);
    CREATE TABLE supervisor_runs(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, conversation_id INTEGER, supervisor_id TEXT,
      goal TEXT, status TEXT, current_round INTEGER, max_rounds INTEGER, credits_used INTEGER,
      history TEXT, created_at TEXT, finished_at TEXT, task_type TEXT, parent_run_id INTEGER,
      root_run_id INTEGER, role TEXT, depth INTEGER, result TEXT, cancel_requested INTEGER DEFAULT 0);
    """)
    conn.execute("INSERT INTO conversations(id,user_id,title) VALUES(1,1,'root')")
    conn.commit(); conn.close()
    async def fake_run(user_id, conversation_id, goal, **kwargs):
        return {"run_id": kwargs.get("run_id"), "status": "completed", "loop": {"content": "ok"}}
    monkeypatch.setattr(agent_runtime.run_service, "run_once", fake_run)


def test_start_root_and_child(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    root = __import__("asyncio").run(agent_runtime.start_root(1, 1, "root task"))
    assert root["status"] == "completed"
    assert agent_runtime.get(root["run_id"])["role"] == "root"
    child = __import__("asyncio").run(agent_runtime.start_child(root["run_id"], "child task"))
    assert child["depth"] == 1
    assert agent_runtime.get(child["run_id"])["parent_run_id"] == root["run_id"]
    assert agent_runtime.result(child["run_id"])["summary"] == "ok"


def test_depth_limit(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    root = __import__("asyncio").run(agent_runtime.start_root(1, 1, "root"))
    agent_runtime._update(root["run_id"], depth=3)
    with pytest.raises(ValueError):
        __import__("asyncio").run(agent_runtime.start_child(root["run_id"], "too deep"))


def test_retry_child(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    root = __import__("asyncio").run(agent_runtime.start_root(1, 1, "root"))
    child = __import__("asyncio").run(agent_runtime.start_child(root["run_id"], "child"))
    out = __import__("asyncio").run(agent_runtime.retry_child(child["run_id"], 1))
    assert out["status"] == "completed"


def test_start_children_bounded(monkeypatch):
    import asyncio
    seen = []
    async def fake_child(parent, goal, **kwargs):
        seen.append(goal)
        return {"run_id": goal, "status": "completed"}
    monkeypatch.setattr(agent_runtime, "start_child", fake_child)
    out = asyncio.run(agent_runtime.start_children(1, [{"goal": "a"}, {"goal": "b"}, {"goal": "c"}, {"goal": "d"}]))
    assert len(out) == 3
    assert len(seen) == 3


def test_subagent_batch_tool_schema():
    from core.services import agent_loop
    schemas = agent_loop._tool_schemas(None, "strict")
    assert any(s.get("function", {}).get("name") == "subagent_batch" for s in schemas)


def test_child_uses_hidden_conversation(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    root = __import__("asyncio").run(agent_runtime.start_root(1, 1, "root"))
    child = __import__("asyncio").run(agent_runtime.start_child(root["run_id"], "child"))
    row = agent_runtime.get(child["run_id"])
    assert row["conversation_id"] != 1


def test_child_failure_does_not_raise_batch(monkeypatch):
    import asyncio
    async def boom(parent, goal, **kwargs):
        raise RuntimeError("child failed")
    monkeypatch.setattr(agent_runtime, "start_child", boom)
    out = asyncio.run(agent_runtime.start_children(1, [{"goal": "a"}, {"goal": "b"}]))
    assert len(out) == 2
    assert all(isinstance(x, Exception) for x in out)
