import sqlite3
import core.db as db
from core.services import credit_ledger_service as ledger


def test_transfer_is_double_entry_and_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "ledger.db"))
    ledger.post_transfer("mint:credits", "user:1", 100, "genesis", "1", "genesis:user:1")
    first = ledger.post_transfer("user:1", "escrow:task:1", 100, "task", "1", "task:1:hold")
    assert first["ok"] and not first["duplicate"]
    assert ledger.get_balance("user:1") == 0
    assert ledger.get_balance("escrow:task:1") == 100
    duplicate = ledger.post_transfer("user:1", "escrow:task:1", 100, "task", "1", "task:1:hold")
    assert duplicate["duplicate"]
    assert ledger.get_balance("escrow:task:1") == 100


def test_transfer_rejects_insufficient_funds(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "ledger.db"))
    try:
        ledger.post_transfer("user:2", "escrow:task:2", 50, "task", "2", "task:2:hold")
    except ValueError as exc:
        assert "insufficient" in str(exc)
    else:
        raise AssertionError("expected insufficient funds")

def test_hold_settle_and_refund(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "ledger.db"))
    ledger.post_transfer("mint:credits", "user:3", 100, "genesis", "3", "genesis:user:3")
    ledger.hold("user:3", "escrow:task:3", 100, "task", "3", "task:3:hold")
    assert ledger.get_balance("escrow:task:3") == 100
    ledger.settle("escrow:task:3", "user:4", 95, "task", "3", "task:3:settle-winner")
    ledger.settle("escrow:task:3", "group:1", 5, "task", "3", "task:3:settle-pool")
    assert ledger.get_balance("user:4") == 95
    assert ledger.get_balance("group:1") == 5
    assert ledger.get_balance("escrow:task:3") == 0


def test_refund_returns_escrow(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "ledger.db"))
    ledger.post_transfer("mint:credits", "user:5", 50, "genesis", "5", "genesis:user:5")
    ledger.hold("user:5", "escrow:task:5", 50, "task", "5", "task:5:hold")
    ledger.refund("escrow:task:5", "user:5", 50, "task", "5", "task:5:refund")
    assert ledger.get_balance("user:5") == 50
    assert ledger.get_balance("escrow:task:5") == 0

def test_cursor_api_uses_caller_transaction(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "ledger.db"))
    ledger.post_transfer("mint:credits", "user:6", 20, "genesis", "6", "genesis:user:6")
    with db.db_cursor(commit=True) as cur:
        ledger.hold_cur(cur, "user:6", "escrow:task:6", 20, "task", "6", "task:6:hold")
    assert ledger.get_balance("user:6") == 0
    assert ledger.get_balance("escrow:task:6") == 20

def test_reconcile_detects_projection_drift(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "ledger.db"))
    conn = sqlite3.connect(str(tmp_path / "ledger.db"))
    conn.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0)")
    conn.execute("INSERT INTO users(id,credits) VALUES(1,10)")
    conn.commit(); conn.close()
    ledger.post_transfer("mint:credits", "user:1", 5, "genesis", "1", "reconcile:user:1")
    with db.db_cursor(commit=True) as cur:
        cur.execute("UPDATE users SET credits=99 WHERE id=1")
    drift = ledger.reconcile_users()
    assert drift and drift[0]["account"] == "user:1"

def test_reconcile_groups_detects_drift(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "ledger.db"))
    conn = sqlite3.connect(str(tmp_path / "ledger.db"))
    conn.execute("CREATE TABLE groups(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0)")
    conn.execute("INSERT INTO groups(id,credits) VALUES(1,10)")
    conn.commit(); conn.close()
    ledger.post_transfer("mint:credits", "group:1", 5, "genesis", "1", "reconcile:group:1")
    with db.db_cursor(commit=True) as cur:
        cur.execute("UPDATE groups SET credits=99 WHERE id=1")
    drift = ledger.reconcile_groups()
    assert drift and drift[0]["account"] == "group:1"

def test_ledger_totals_by_namespace(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "totals.db"))
    ledger.post_transfer("mint:credits", "user:1", 10, "genesis", "1", "tot:1")
    ledger.post_transfer("mint:credits", "group:1", 5, "genesis", "2", "tot:2")
    totals = ledger.ledger_totals()["totals"]
    assert totals["user"] == 10
    assert totals["group"] == 5
    assert totals["mint"] == -15
