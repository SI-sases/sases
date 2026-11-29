import sqlite3

from agi import operator_loop


def test_operator_loop_stops_repeat(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    payload = {"intent": "execute", "task": "继续", "backlog": {"queued": 0}}
    count, looped = operator_loop.observe(conn, 1, payload)
    assert count == 1 and looped is False
    count, looped = operator_loop.observe(conn, 1, payload)
    assert count == 2 and looped is True
    conn.close()
