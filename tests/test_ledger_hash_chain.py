import sqlite3
import core.db as db
from core.services import credit_ledger_service as led


def _setup(path):
    c=sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0);
    """); c.commit(); c.close()


def test_hash_chain_and_idempotency(tmp_path, monkeypatch):
    path=str(tmp_path/'l.db'); _setup(path); monkeypatch.setattr(db,'DB_PATH',path)
    led.post_transfer('mint:test','user:1',10,'grant','1','k1')
    led.post_transfer('mint:test','user:1',5,'grant','2','k2')
    led.post_transfer('mint:test','user:1',10,'grant','1','k1')
    c=sqlite3.connect(path); rows=c.execute("SELECT seq,prev_hash,hash FROM credit_ledger ORDER BY seq").fetchall(); c.close()
    assert [r[0] for r in rows]==[1,2]
    assert rows[1][1]==rows[0][2]
    assert len(rows[1][2])==64
