from agi import harness_bridge
from agi.tools import build_default_registry


def test_canonical_harness_names_exist():
    reg = build_default_registry()
    for name in ("http.download", "ui.capture", "ui.click", "ui.type", "verify.run"):
        assert reg.get(name).id == name


def test_bridge_forwards_module(monkeypatch):
    calls = []
    monkeypatch.setattr(harness_bridge, "invoke", lambda m, a: calls.append((m, a)) or {"ok": True})
    reg = build_default_registry()
    assert reg.invoke("main", "http.download", {"url": "https://example.com/a", "path": "a"})["ok"] is True
    assert calls[0][0] == "http_download"


def test_verify_run_dispatches_and_rejects_unknown(monkeypatch):
    calls = []
    monkeypatch.setattr(harness_bridge, "invoke", lambda m, a: calls.append(m) or {"ok": True})
    reg = build_default_registry()
    assert reg.invoke("main", "verify.run", {"kind": "syntax", "path": "a.py"})["ok"] is True
    assert calls == ["verify_syntax"]
    out = reg.invoke("main", "verify.run", {"kind": "nope"})
    assert out["ok"] is False
    assert out["error_code"] == "E_UNKNOWN"
