import core.db as db
from core.hive import fencing


def test_fencing_acquire_and_step_down(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "fence.db"))
    a = fencing.acquire("node-a", ttl_seconds=30)
    assert a["ok"] and a["epoch"] == 1
    assert fencing.validate("node-a", 1)
    assert not fencing.validate("node-b", 1)
    fencing.step_down("node-a")
    assert not fencing.validate("node-a", 1)
    b = fencing.acquire("node-b", ttl_seconds=30)
    assert b["ok"] and b["epoch"] == 2
    assert fencing.validate("node-b", 2)


def test_fence_apply_state_is_shared_shape(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "fence2.db"))
    fencing.apply_state("hz", 7, "2099-01-01T00:00:00")
    assert fencing.validate("hz", 7)
    assert not fencing.validate("peer", 7)
