import sqlite3

from agi import approvals, backlog, routes_approvals


class _Handler:
    def __init__(self, db_path):
        self.agi = type("Agi", (), {"db_path": db_path, "registry": type("R", (), {"invoke": lambda *a, **k: {"ok": True}})()})()
        self.sent = []

    def _send(self, status, body):
        self.sent.append((status, body))


def _task(db, goal):
    return backlog.add(db, goal, [{"tool": "fs.read", "args": {"path": "README.md"}}], requires_approval=1)


def test_allow_queues_backlog(tmp_path):
    db_path = str(tmp_path / "agi.db")
    db = sqlite3.connect(db_path)
    backlog.ensure_schema(db)
    approvals.ensure_schema(db)
    task_id = _task(db, "allow test")
    approval_id = approvals.create(db, "backlog.execute", {"task_id": task_id}, "test", "high", "")
    handler = _Handler(db_path)
    routes_approvals.handle_post(handler, "/approvals/decide", {"id": approval_id, "decision": "allow", "decided_by": "test"})
    assert handler.sent[-1][0] == 200
    assert backlog.get(db, task_id)["status"] == "queued"
    db.close()


def test_deny_skips_backlog(tmp_path):
    db_path = str(tmp_path / "agi.db")
    db = sqlite3.connect(db_path)
    backlog.ensure_schema(db)
    approvals.ensure_schema(db)
    task_id = _task(db, "deny test")
    approval_id = approvals.create(db, "backlog.execute", {"task_id": task_id}, "test", "high", "")
    handler = _Handler(db_path)
    routes_approvals.handle_post(handler, "/approvals/decide", {"id": approval_id, "decision": "deny", "decided_by": "test"})
    assert handler.sent[-1][0] == 200
    assert backlog.get(db, task_id)["status"] == "skipped"
    db.close()
