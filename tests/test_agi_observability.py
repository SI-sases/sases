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


def test_trace_signals_state_stall_and_oscillation():
    from agi.observability import analyze_trace
    rows = [
        {"action_hash": "a1", "state_hash": "s", "progress_hash": "p1"},
        {"action_hash": "a2", "state_hash": "s", "progress_hash": "p2"},
        {"action_hash": "a3", "state_hash": "s", "progress_hash": "p3"},
        {"action_hash": "a4", "state_hash": "s", "progress_hash": "p4"},
    ]
    out = analyze_trace(rows)
    assert any(s["type"] == "state_stall" for s in out["signals"])
    osc = [
        {"action_hash": "a", "state_hash": "1", "progress_hash": "1"},
        {"action_hash": "b", "state_hash": "2", "progress_hash": "2"},
        {"action_hash": "a", "state_hash": "3", "progress_hash": "3"},
        {"action_hash": "b", "state_hash": "4", "progress_hash": "4"},
    ]
    assert any(s["type"] == "oscillation" for s in analyze_trace(osc)["signals"])


def test_summary_counts_incidents(tmp_path):
    import sqlite3
    from agi import incidents
    from agi.observability import summary
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    incidents.create(conn, "a1", "local", "x", "selector")
    out = summary(conn)
    assert out["ok"] is True
    assert out["incidents"].get("open") == 1
    assert out["failures"].get("selector") == 1
    conn.close()
