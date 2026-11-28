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
    assert "spawned=[1, 2]" in executed["markdown"]


def test_operator_waits_for_spawned_agents(tmp_path, monkeypatch):
    db = str(tmp_path / "agi.db")
    monkeypatch.setenv("SASES_AGI_DB", db)
    operator_store.create(conn=None) if False else None
    seen = []
    def fake_run(_db):
        return {"ok": True, "spawned": [1], "agents": ["a1"]}
    monkeypatch.setattr(operator.scheduler, "run_once", fake_run)
    monkeypatch.setattr(operator, "_wait_agent", lambda aid, timeout=30: seen.append(aid) or {"ok": True})
    out = operator.chat("继续", 0, 1)
    assert out["intent"] == "execute"
    assert "a1" in seen
