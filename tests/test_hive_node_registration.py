import os

import core.db as db
from core.api_routes import hive_routes
from core.node import identity, register_client, registry


def test_my_url_uses_configured_url(monkeypatch):
    monkeypatch.setenv("SASES_NODE_URL", "http://127.0.0.1:8001")
    assert register_client._my_url() == "http://127.0.0.1:8001"


def test_hive_register_requires_token(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "reg.db"))
    monkeypatch.setattr(identity, "verify", lambda *a, **k: True)
    monkeypatch.setattr(registry, "upsert_node", lambda *a, **k: None)
    monkeypatch.setattr(registry, "list_nodes", lambda *a, **k: [])
    from core.hive import config as hive_config
    monkeypatch.setattr(hive_config, "HIVE_TOKEN", "secret")
    body = {"node_id": "node-A", "url": "http://127.0.0.1:8001", "role": "master",
            "public_key": "pk", "signature": "sig"}
    bad = hive_routes.hive_register(body, authorization="Bearer wrong")
    assert bad.get("ok") is False
    good = hive_routes.hive_register(body, authorization="Bearer secret")
    assert good.get("ok") is True


def test_register_http_header(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    monkeypatch.setattr(identity, "verify", lambda *a, **k: True)
    monkeypatch.setattr(registry, "upsert_node", lambda *a, **k: None)
    monkeypatch.setattr(registry, "list_nodes", lambda *a, **k: [])
    from core.hive import config as hive_config
    monkeypatch.setattr(hive_config, "HIVE_TOKEN", "secret")
    app = FastAPI(); app.include_router(hive_routes.router)
    c = TestClient(app)
    body = {"node_id": "n", "url": "http://x", "role": "slave", "public_key": "p", "signature": "s"}
    assert c.post("/hive/register", json=body).json()["ok"] is False
    assert c.post("/hive/register", json=body, headers={"Authorization": "Bearer secret"}).json()["ok"] is True

