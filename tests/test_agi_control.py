import sqlite3

from agi import control


def test_control_command_queue(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    cid = control.issue(conn, "pause", "node-GZ", {"reason": "test"})
    items = control.pending(conn)
    assert items and items[0]["command"] == "pause"
    assert control.ack(conn, cid) is True
    assert control.pending(conn) == []
    assert control.finish(conn, cid, {"paused": True}) is True
    conn.close()


def test_invalid_command(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    try:
        control.issue(conn, "execute_everything")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid command accepted")
    conn.close()
