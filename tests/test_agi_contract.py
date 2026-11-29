import sqlite3
from types import SimpleNamespace

from agi import agents, incidents, notifications
from agi import routes_core, routes_misc


class Handler:
    def __init__(self, db):
        self.agi = SimpleNamespace(db_path=str(db))
        self.last = None

    def _send(self, code, body):
        self.last = (code, body)


def test_contract_feedback_and_agents(tmp_path):
    db = tmp_path / "agi.db"
    conn = sqlite3.connect(db)
    agents.ensure_schema(conn)
    incidents.ensure_schema(conn)
    notifications.ensure_schema(conn)
    conn.close()
    h = Handler(db)
    assert routes_misc.handle_get(h, "/feedback") is True
    assert h.last[0] == 200
    assert h.last[1]["ok"] is True
    assert routes_core.handle_get(h, "/agents") is True
    assert h.last[0] == 200
    assert "agents" in h.last[1]


def test_contract_unknown_route_is_not_claimed(tmp_path):
    h = Handler(tmp_path / "agi.db")
    assert routes_misc.handle_get(h, "/not-a-route") is False
    assert routes_core.handle_get(h, "/not-a-route") is False
