from core.services.entitlement_port import NoopEntitlement


def test_noop_allows_community():
    e = NoopEntitlement()
    assert e.check("user:1", "chat") is True
    assert e.balance("user:1") == 0
    r = e.reserve("user:1", 1, "k1")
    assert r["ok"] is True
    assert e.settle(r["reservation_id"])["ok"] is True
    assert e.refund(r["reservation_id"])["ok"] is True
    assert e.history("user:1") == []
