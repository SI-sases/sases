import sqlite3

import core.db as db
from core.services import market_service
from core.services import credit_ledger_service as ledger


def test_market_accept_uses_ledger(tmp_path, monkeypatch):
    path = str(tmp_path / "market.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0, username TEXT);
    CREATE TABLE market_orders(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, order_type TEXT,
      description TEXT, price REAL, status TEXT, accepted_by INTEGER, created_at TEXT);
    CREATE TABLE contribution_log(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, action TEXT,
      event_type TEXT, points REAL, detail TEXT, created_at TEXT);
    """)
    conn.execute("INSERT INTO users(id,credits,username) VALUES(1,100,'buyer')")
    conn.execute("INSERT INTO users(id,credits,username) VALUES(2,0,'seller')")
    conn.execute("INSERT INTO market_orders(user_id,order_type,description,price,status) VALUES(1,'buy_compute','cpu',20,'open')")
    conn.commit(); conn.close()
    result = market_service.accept_order(2, 1)
    assert result["status"] == "completed"
    assert ledger.get_balance("user:1") == 80
    assert ledger.get_balance("user:2") == 19
    assert ledger.get_balance("platform:fee") == 1
