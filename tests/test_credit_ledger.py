import core.db as db
from core.services import credit_ledger_service as ledger


def test_transfer_is_double_entry_and_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "ledger.db"))
    ledger.post_transfer("mint:credits", "user:1", 100, "genesis", "1", "genesis:user:1")
    first = ledger.post_transfer("user:1", "escrow:task:1", 100, "task", "1", "task:1:hold")
    assert first["ok"] and not first["duplicate"]
    assert ledger.get_balance("user:1") == 0
    assert ledger.get_balance("escrow:task:1") == 100
    duplicate = ledger.post_transfer("user:1", "escrow:task:1", 100, "task", "1", "task:1:hold")
    assert duplicate["duplicate"]
    assert ledger.get_balance("escrow:task:1") == 100


def test_transfer_rejects_insufficient_funds(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "ledger.db"))
    try:
        ledger.post_transfer("user:2", "escrow:task:2", 50, "task", "2", "task:2:hold")
    except ValueError as exc:
        assert "insufficient" in str(exc)
    else:
        raise AssertionError("expected insufficient funds")
