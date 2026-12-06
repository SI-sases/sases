import asyncio
from datetime import datetime, timedelta

from core import config
from core.api_routes import hive_routes


def test_transfer_ignored_on_wrong_target_node(monkeypatch):
    monkeypatch.setattr(config, "HIVE_NODE_ID", "node-A")
    body = {"tx_id": "tx1", "target_node": "node-B", "idempotency_key": "k1",
            "sender_sases_id": "a", "target_sases_id": "b", "amount": 1,
            "credit_protocol": "sases-credit-v1"}
    assert asyncio.run(hive_routes.sync_transfer(body))["status"] == "ignored"


def test_transfer_expired_event_rejected(monkeypatch):
    monkeypatch.setattr(config, "HIVE_NODE_ID", "node-A")
    body = {"tx_id": "tx2", "target_node": "node-A", "idempotency_key": "k2",
            "sender_sases_id": "a", "target_sases_id": "b", "amount": 1,
            "credit_protocol": "sases-credit-v1",
            "created_at": (datetime.now() - timedelta(minutes=30)).isoformat()}
    assert asyncio.run(hive_routes.sync_transfer(body))["status"] == "expired"


def test_transfer_endpoint_returns_expired_over_http(monkeypatch):
    from datetime import datetime, timedelta
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from core import config
    from core.api_routes import hive_routes
    monkeypatch.setattr(config, "HIVE_NODE_ID", "node-A")
    app = FastAPI(); app.include_router(hive_routes.router)
    body = {"tx_id": "tx3", "target_node": "node-A", "idempotency_key": "k3",
            "sender_sases_id": "a", "target_sases_id": "b", "amount": 1,
            "credit_protocol": "sases-credit-v1",
            "created_at": (datetime.now() - timedelta(minutes=30)).isoformat()}
    r = TestClient(app).post("/hive/sync/transfer", json=body)
    assert r.status_code == 200
    assert r.json()["status"] == "expired"
