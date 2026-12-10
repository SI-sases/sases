import agi.subagent_tools as sub


def test_retry_requires_run_id(monkeypatch):
    calls = []
    monkeypatch.setattr(sub, "_call", lambda *a, **k: calls.append((a, k)) or {"ok": True})
    assert sub.retry({})["ok"] is False
    assert calls == []


def test_retry_calls_supervisor_route(monkeypatch):
    calls = []
    monkeypatch.setattr(sub, "_call", lambda method, path, body: calls.append((method, path, body)) or {"ok": True})
    out = sub.retry({"run_id": 42})
    assert out["ok"] is True
    assert calls == [("POST", "/agent-runtime/runs/42/retry", {})]
