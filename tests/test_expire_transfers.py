import importlib.util
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import core.db as db
from core.services import credit_ledger_service as ledger
from core.services import cross_node_transfer_service as xt

PATH = Path(__file__).resolve().parents[1] / "scripts" / "expire_cross_transfers.py"
spec = importlib.util.spec_from_file_location("expire_cross_transfers", PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_expire_refunds_stale_pending(tmp_path, monkeypatch):
    path = str(tmp_path / "expire.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0)")
    conn.execute("INSERT INTO users(id,credits) VALUES(1,5)")
    conn.commit(); conn.close()
    c = xt.create(1, "sases_a", "sases_b", 2)
    with db.db_cursor(commit=True) as cur:
        cur.execute("UPDATE cross_node_transfers SET created_at=? WHERE tx_id=?",
                    ((datetime.now() - timedelta(minutes=40)).isoformat(), c["tx_id"]))
    monkeypatch.setattr(mod, "_peer_applied", lambda tx_id: False)
    monkeypatch.setenv("SASES_CROSS_TRANSFER_AUTO_REFUND", "1")
    assert mod.main() == 0
    assert xt.get(c["tx_id"])["status"] == "refunded"
    assert ledger.get_balance("user:1") == 5
