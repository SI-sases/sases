import core.db as db
from core.services import hive_event_service


def test_event_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "hive.db"))
    event = {"event_id": "e1", "idempotency_key": "k1", "origin_node": "n1",
             "aggregate_type": "credit", "aggregate_id": "a1", "sequence": 1,
             "payload": {"amount": 5}}
    first = hive_event_service.record_event(event)
    second = hive_event_service.record_event(event)
    assert first["ok"] and not first["duplicate"]
    assert second["ok"] and second["duplicate"]
    assert len(hive_event_service.list_events()) == 1


def test_event_requires_fields(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "hive2.db"))
    assert not hive_event_service.record_event({})["ok"]

def test_hive_outbox_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "hive3.db"))
    event = {"event_id": "o1", "idempotency_key": "ok1", "aggregate_type": "credit"}
    first = hive_event_service.enqueue(event)
    second = hive_event_service.enqueue(event)
    assert first["ok"] and not first["duplicate"]
    assert second["duplicate"]
    assert len(hive_event_service.pending()) == 1
