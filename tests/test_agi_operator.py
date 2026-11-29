import sqlite3

from agi import operator, operator_store


def test_operator_status_and_execute(tmp_path, monkeypatch):
    db = str(tmp_path / "agi.db")
    monkeypatch.setenv("SASES_AGI_DB", db)
    conn = sqlite3.connect(db)
    operator_store.create(conn, 1, "s")
    conn.close()
    calls = {"n": 0}
    def fake_run(db):
        calls["n"] += 1
        return {"ok": True, "spawned": [calls["n"]] if calls["n"] < 3 else []}
    monkeypatch.setattr(operator.scheduler, "run_once", fake_run)
    status = operator.chat("现在到哪了", 1, 1)
    assert status["intent"] == "status"
    assert "现状" in status["markdown"]
    executed = operator.chat("根据建议和优先级执行", 1, 1)
    assert executed["intent"] == "execute"
    assert "后台执行" in executed["markdown"]


def test_operator_waits_for_spawned_agents(tmp_path, monkeypatch):
    db = str(tmp_path / "agi.db")
    monkeypatch.setenv("SASES_AGI_DB", db)
    operator_store.create(conn=None) if False else None
    seen = []
    def fake_run(_db):
        return {"ok": True, "spawned": [1], "agents": ["a1"]}
    monkeypatch.setattr(operator.scheduler, "run_once", fake_run)
    monkeypatch.setattr(operator, "_wait_agent", lambda aid, timeout=30: seen.append(aid) or {"ok": True})
    operator._run_until_blocked(5, 0)
    assert "a1" in seen


def test_optimization_enqueue_creates_approval_tasks(tmp_path, monkeypatch):
    from agi import optimization
    import sqlite3
    db = str(tmp_path / "agi.db")
    monkeypatch.setattr(optimization.optimizer, "analyze", lambda conn: {"suggestions": [{"failure_type": "loop", "suggestion": "fix"}]})
    conn = sqlite3.connect(db)
    ids = optimization.enqueue(conn)
    assert len(ids) == 1
    conn.close()
