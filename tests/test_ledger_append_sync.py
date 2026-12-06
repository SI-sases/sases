from core.ledger.ledger import SYNC_TABLES


def test_credit_ledger_is_synced():
    tables = [t for t, _ in SYNC_TABLES]
    assert "credit_ledger" in tables


def test_credit_ledger_sync_is_append_only():
    text = (__import__("pathlib").Path(__file__).resolve().parents[1] / "core" / "ledger" / "sync.py").read_text(encoding="utf-8")
    assert "DELETE FROM credit_ledger" not in text
    assert "OR IGNORE " in text
