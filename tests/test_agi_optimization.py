import sqlite3

from agi import backlog, optimization


def test_enqueue_code_task_has_verify_fields(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    tid = optimization.enqueue_code_task(conn, "code fix", ["agi/optimizer.py"],
                                         [{"tool": "fs.read", "args": {"path": "agi/optimizer.py"}}],
                                         ["tests/test_agi_optimizer.py"])
    row = backlog.get(conn, tid)
    assert row["verify"] == 1
    assert "agi/optimizer.py" in row["verify_files"]
    assert row["requires_approval"] == 1
    conn.close()
