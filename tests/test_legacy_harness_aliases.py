from agi import harness_bridge
from agi.tools import build_default_registry


def test_legacy_harness_aliases_exist():
    reg = build_default_registry()
    for name in ("http_download", "screen_capture", "screen_click", "screen_type",
                 "verify_syntax", "verify_claim"):
        assert name in reg._aliases


def test_legacy_alias_routes_to_canonical(monkeypatch):
    calls = []
    monkeypatch.setattr(harness_bridge, "invoke",
                        lambda m, a: calls.append((m, a)) or {"ok": True})
    reg = build_default_registry()
    assert reg.invoke("main", "http_download", {"url": "https://example.com/x", "path": "x"})["ok"]
    assert calls[0][0] == "http_download"
    calls.clear()
    assert reg.invoke("main", "verify_syntax", {"path": "a.py"})["ok"]
    assert calls[0][0] == "verify_syntax"
