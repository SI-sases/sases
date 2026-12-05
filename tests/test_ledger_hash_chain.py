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


def test_backfill_and_events(tmp_path, monkeypatch):
    path=str(tmp_path/'legacy.db')
    c=sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE credit_accounts(account TEXT PRIMARY KEY, asset_type TEXT, balance REAL, updated_at TEXT);
    CREATE TABLE credit_ledger(id INTEGER PRIMARY KEY AUTOINCREMENT, transaction_id TEXT UNIQUE,
      idempotency_key TEXT UNIQUE, business_type TEXT, business_id TEXT, from_account TEXT, to_account TEXT,
      amount REAL, asset_type TEXT, detail TEXT, created_at TEXT);
    INSERT INTO credit_ledger(transaction_id,idempotency_key,business_type,business_id,from_account,to_account,amount,asset_type,detail,created_at)
      VALUES('t1','k1','grant','','mint:test','user:1',1,'credits','','2026-01-01');
    INSERT INTO credit_ledger(transaction_id,idempotency_key,business_type,business_id,from_account,to_account,amount,asset_type,detail,created_at)
      VALUES('t2','k2','grant','','mint:test','user:1',2,'credits','','2026-01-02');
    """)
    c.commit(); c.close()
    monkeypatch.setattr(db,'DB_PATH',path)
    assert led.backfill_hash_chain()==2
    c=sqlite3.connect(path); rows=c.execute("SELECT seq,prev_hash,hash FROM credit_ledger ORDER BY seq").fetchall(); c.close()
    assert [r[0] for r in rows]==[1,2] and rows[1][1]==rows[0][2]
    from core.hive import api
    out=api.hive_ledger_events(0, 10)
    assert len(out["events"])==2 and out["next_seq"]==2


def test_rebuild_projections(tmp_path, monkeypatch):
    path=str(tmp_path/'r.db'); _setup(path); monkeypatch.setattr(db,'DB_PATH',path)
    led.post_transfer('mint:test','user:1',10,'grant','1','k1')
    led.post_transfer('user:1','user:2',4,'spend','2','k2')
    c=sqlite3.connect(path); c.execute("UPDATE credit_accounts SET balance=0"); c.commit(); c.close()
    led.rebuild_projections()
    assert led.get_balance('user:1')==6
    assert led.get_balance('user:2')==4


def test_sync_cursor_and_snapshot(tmp_path, monkeypatch):
    path=str(tmp_path/'c.db'); _setup(path); monkeypatch.setattr(db,'DB_PATH',path)
    c=sqlite3.connect(path)
    c.execute("CREATE TABLE ledger_sync_cursors(peer TEXT PRIMARY KEY,last_seq INTEGER,updated_at TEXT)")
    c.commit(); c.close()
    led.post_transfer('mint:test','user:1',10,'grant','1','k1')
    assert led.get_sync_cursor('peer-a')==0
    led.set_sync_cursor('peer-a',1)
    assert led.get_sync_cursor('peer-a')==1
    from core.hive import api
    assert api.hive_ledger_snapshot()['seq']==1


def test_apply_credit_events_append_only(tmp_path, monkeypatch):
    path=str(tmp_path/'e.db'); _setup(path); monkeypatch.setattr(db,'DB_PATH',path)
    led.post_transfer('mint:test','user:1',10,'grant','1','k1')
    c=sqlite3.connect(path); row=c.execute("SELECT hash,seq FROM credit_ledger").fetchone(); c.close()
    event={"transaction_id":"t2","idempotency_key":"k2","business_type":"grant","from_account":"mint:test",
           "to_account":"user:1","amount":2,"seq":2,"prev_hash":row[0],"hash":"h2"}
    from core.ledger import sync
    assert sync.apply_credit_events([event])==1
    assert sync.apply_credit_events([event])==0
