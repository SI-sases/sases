import sqlite3

from agi import backlog, next_action


def test_next_action_returns_ready_task_once(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    tid = backlog.add(conn, "guangzhou verify", [{"tool": "fs.read", "args": {"path": "README.md"}}])
    item = next_action.next_task(conn)
    assert item["kind"] == "task" and item["id"] == tid
    next_action.mark(conn, tid, "agent-1", "dispatched")
    assert next_action.next_task(conn)["kind"] == "idle"
    conn.close()
