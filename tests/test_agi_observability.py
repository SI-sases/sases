from agi.observability import action_hash, progress_hash, state_hash


def test_observability_hashes_are_stable():
    args = {"path": "README.md"}
    assert action_hash("fs.read", args) == action_hash("fs.read", args)
    result = {"url": "https://x", "title": "T", "text": "hello"}
    assert state_hash(result) == state_hash(dict(result))
    assert progress_hash(1, {"path": "a"}) != progress_hash(2, {"path": "a"})


def test_trace_signals_detect_action_repeat():
    from agi.observability import analyze_trace
    rows = [{"action_hash": "a", "state_hash": "s", "progress_hash": "p"}] * 3
    out = analyze_trace(rows)
    assert out["loop_suspected"] is True
    assert any(s["type"] == "action_repeat" for s in out["signals"])
