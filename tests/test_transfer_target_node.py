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
