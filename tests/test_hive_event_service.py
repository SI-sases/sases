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

def test_hive_dispatch_marks_sent(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "hive4.db"))
    hive_event_service.enqueue({"event_id": "d1", "idempotency_key": "dk1", "aggregate_type": "credit", "payload": {"x": 1}})
    result = hive_event_service.dispatch_once(peers=["mock://peer"], poster=lambda peer, payload: True)
    assert result["sent"] == 1
    assert hive_event_service.pending() == []


def test_hive_dispatch_dead_letters_after_retries(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "hive5.db"))
    hive_event_service.enqueue({"event_id": "d2", "idempotency_key": "dk2", "aggregate_type": "credit"})
    for _ in range(5):
        hive_event_service.dispatch_once(peers=["mock://peer"], poster=lambda peer, payload: False)
    assert hive_event_service.pending() == []

def test_hive_dead_letter_replay(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "hive6.db"))
    hive_event_service.enqueue({"event_id": "r1", "idempotency_key": "rk1", "aggregate_type": "credit"})
    for _ in range(5):
        hive_event_service.dispatch_once(peers=["mock://peer"], poster=lambda p, x: False)
    assert hive_event_service.dead_letters()
    assert hive_event_service.replay_dead("r1")
    assert hive_event_service.pending()

def test_hive_dispatch_respects_aggregate_sequence(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "hive7.db"))
    base = {"aggregate_type": "credit", "aggregate_id": "acct-1"}
    hive_event_service.enqueue(dict(base, event_id="s2", idempotency_key="sk2", sequence=2))
    hive_event_service.enqueue(dict(base, event_id="s1", idempotency_key="sk1", sequence=1))
    seen = []
    hive_event_service.dispatch_once(peers=["mock://peer"], poster=lambda p, x: seen.append(x["event_id"]) or True)
    assert seen == ["s1"]
    assert [x["event_id"] for x in hive_event_service.pending()] == ["s2"]
    hive_event_service.dispatch_once(peers=["mock://peer"], poster=lambda p, x: seen.append(x["event_id"]) or True)
    assert seen == ["s1", "s2"]

def test_hive_stats(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "hive8.db"))
    hive_event_service.record_event({"event_id": "st1", "idempotency_key": "stk1", "aggregate_type": "credit"})
    hive_event_service.enqueue({"event_id": "st2", "idempotency_key": "stk2", "aggregate_type": "credit"})
    stats = hive_event_service.stats()
    assert stats["events"] == 1
    assert stats["pending"] == 1

def test_hive_event_filter_and_detail(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "hive9.db"))
    hive_event_service.record_event({"event_id": "f1", "idempotency_key": "fk1", "aggregate_type": "credit", "aggregate_id": "a", "payload": {"x": 1}})
    hive_event_service.record_event({"event_id": "f2", "idempotency_key": "fk2", "aggregate_type": "message", "aggregate_id": "b"})
    assert len(hive_event_service.list_events(aggregate_type="credit")) == 1
    assert hive_event_service.get_event("f1")["payload_json"]

def test_hive_event_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "hive10.db"))
    hive_event_service.record_event({"event_id": "old1", "idempotency_key": "oldk1", "aggregate_type": "credit"})
    with db.db_cursor(commit=True) as cur:
        cur.execute("UPDATE hive_events SET created_at='2020-01-01T00:00:00' WHERE event_id='old1'")
    result = hive_event_service.archive_events(days=30)
    assert result["archived"] == 1
    assert hive_event_service.list_events() == []

def test_hive_alert_record(tmp_path, monkeypatch):
    import core.db as db
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "alerts.db"))
    from core.services import hive_alert_service
    assert hive_alert_service.record("test", {"x": 1})["ok"]
    assert hive_alert_service.list_alerts()[0]["payload_json"]


def test_dispatch_respects_batch_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "hive11.db"))
    for i in range(51):
        hive_event_service.enqueue({"event_id": f"b{i}", "idempotency_key": f"bk{i}", "aggregate_type": "credit"})
    seen = []
    first = hive_event_service.dispatch_once(peers=["mock://peer"], poster=lambda p, x: seen.append(x["event_id"]) or True, limit=50)
    assert first["sent"] == 50
    assert len(hive_event_service.pending()) == 1
    second = hive_event_service.dispatch_once(peers=["mock://peer"], poster=lambda p, x: seen.append(x["event_id"]) or True, limit=50)
    assert second["sent"] == 1
    assert len(seen) == 51
