from agi.tools import build_default_registry


def test_node_inspect_unifies_health_version(monkeypatch):
    reg = build_default_registry()
    main = {t.id for t in reg.for_profile("main")}
    assert "node" in main
    assert "node.health" not in main
    assert "node.version" not in main
    out = reg.invoke("main", "node", {"action": "version"})
    assert out["ok"] is True
