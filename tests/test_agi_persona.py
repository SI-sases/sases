import sqlite3

from agi import persona


def test_persona_modes_and_render(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    assert persona.get_mode(conn, 1) == "work"
    assert persona.set_mode(conn, 1, "fish") == "fish"
    assert persona.get_mode(conn, 1) == "fish"
    state = {"agents": {"active": 3}, "incidents": {"open": 1}, "backlog": {"queued": 2}}
    assert "鱼" in persona.render(state, "x", "fish")
    assert persona.render(state, "x", "brief").startswith("agents=")
    conn.close()


def test_persona_per_conversation(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    persona.set_conversation_mode(conn, 7, "fish")
    assert persona.get_conversation_mode(conn, 7, 1) == "fish"
    assert persona.get_mode(conn, 1) == "work"
    conn.close()
