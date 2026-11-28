import sqlite3

from agi import operator, operator_store


def test_operator_status_and_execute(tmp_path, monkeypatch):
    db = str(tmp_path / "agi.db")
    monkeypatch.setenv("SASES_AGI_DB", db)
    conn = sqlite3.connect(db)
    operator_store.create(conn, 1, "s")
    conn.close()
    monkeypatch.setattr(operator.scheduler, "run_once", lambda db: {"ok": True, "spawned": [1]})
    status = operator.chat("现在到哪了", 1, 1)
    assert status["intent"] == "status"
    assert "现状" in status["markdown"]
    executed = operator.chat("根据建议和优先级执行", 1, 1)
    assert executed["intent"] == "execute"
    assert "spawned" in executed["markdown"]
