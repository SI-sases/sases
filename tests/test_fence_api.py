import sqlite3

import httpx

import core.db as db
from core import config
from core.api_routes import hive_routes
from core.hive import fencing


def _setup(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "fence_api.db"))
    monkeypatch.setattr(config, "HIVE_NODE_ID", "hz")
    monkeypatch.setattr(config, "HIVE_PEERS", ["http://peer"])
    from core.hive import config as hive_config
    monkeypatch.setattr(hive_config, "HIVE_TOKEN", "secret")


def test_acquire_sync_step_down(monkeypatch, tmp_path):
    _setup(tmp_path, monkeypatch)
    calls = []
    class R:
        status_code = 200
    monkeypatch.setattr(httpx, "post", lambda *a, **k: calls.append((a, k)) or R())
    res = hive_routes.hive_fence_acquire({"ttl_seconds": 60})
    assert res["ok"] and res["epoch"] == 1
    assert fencing.validate("hz", 1)
    assert calls
    assert hive_routes.hive_fence_sync({"leader_id": "hz", "epoch": 1, "lease_until": res["lease_until"]},
                                       authorization="Bearer secret")["active"] is True
    hive_routes.hive_fence_step_down()
    assert not fencing.state()["active"]
