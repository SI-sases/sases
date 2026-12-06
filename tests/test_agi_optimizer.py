import sqlite3

from agi import incidents, optimizer


def test_optimizer_suggests_selector_fix(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    incidents.create(conn, "a1", "local", "publish", "selector: not found")
    incidents.create(conn, "a2", "local", "publish", "selector: not found")
    out = optimizer.analyze(conn)
    assert out["ok"] is True
    assert out["counts"]["selector"] == 2
    assert any("role/name" in s["suggestion"] for s in out["suggestions"])
    conn.close()
