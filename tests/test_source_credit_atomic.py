import sqlite3
import pytest

import core.db as db
from core import config
from core.services import hive_event_service, source_credit_service as sc


def _setup(tmp_path, monkeypatch):
    path = str(tmp_path / "src.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, sases_id TEXT)")
    conn.execute("INSERT INTO users(id,sases_id) VALUES(1,'sases_a')")
    conn.commit(); conn.close()
    monkeypatch.setattr(config, "HIVE_MODE", "alert")
    monkeypatch.setattr(config, "HIVE_NODE_ID", "n1")
    monkeypatch.setattr(config, "HIVE_PEERS", ["http://peer"])


def test_source_credit_writes_outbox(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    r = sc.accrue(1, "req1", 1_000_000)
    assert r["reward"] == 1
    with db.db_cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM hive_outbox WHERE event_id='source_credit:req1'")
        assert cur.fetchone()["c"] == 1


def test_source_credit_rolls_back_if_outbox_fails(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    def boom(*a, **k):
        raise RuntimeError("outbox down")
    monkeypatch.setattr(hive_event_service, "enqueue_cur", boom)
    with pytest.raises(RuntimeError):
        sc.accrue(1, "req2", 1_000_000)
    with db.db_cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM source_credit_ledger WHERE request_id='req2'")
        assert cur.fetchone()["c"] == 0
