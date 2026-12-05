import sqlite3

import core.db as db
from core.services import cross_node_transfer_service as xt
from core.services import credit_ledger_service as ledger


def _setup(tmp_path, monkeypatch):
    path = str(tmp_path / "xt.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0)")
    conn.execute("INSERT INTO users(id,credits) VALUES(1,100)")
    conn.commit(); conn.close()


def test_cross_transfer_ack(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    created = xt.create(1, "sases_a", "sases_b", 10)
    assert created["status"] == "pending"
    assert ledger.get_balance("user:1") == 90
    assert ledger.get_balance("escrow:transfer:" + created["tx_id"]) == 10
    assert xt.ack(created["tx_id"])["status"] == "settled"
    assert ledger.get_balance("escrow:transfer:" + created["tx_id"]) == 0
    assert ledger.get_balance("platform:clearing") == 10


def test_cross_transfer_refund(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    created = xt.create(1, "sases_a", "sases_b", 10)
    assert xt.refund(created["tx_id"])["status"] == "refunded"
    assert ledger.get_balance("user:1") == 100
    assert ledger.get_balance("escrow:transfer:" + created["tx_id"]) == 0

def test_cross_transfer_idempotency(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    a = xt.create(1, "sases_a", "sases_b", 5, "same-key")
    b = xt.create(1, "sases_a", "sases_b", 5, "same-key")
    assert a["tx_id"] == b["tx_id"]
    assert b["duplicate"] is True
    from core.services import credit_ledger_service as l
    assert l.get_balance("user:1") == 95
