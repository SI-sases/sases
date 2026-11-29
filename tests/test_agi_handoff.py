import sqlite3

from agi import agents, handoff, incidents


def test_handoff_claim_and_finish(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    aid = agents.spawn(conn, "local", {"goal": "g"}, name="g", goal="g")
    agents.finish(conn, aid, "failed", {"ok": False, "error": "selector"})
    iid = incidents.create(conn, aid, "local", "g", "selector")
    incident = incidents.get(conn, iid)
    assert handoff.should_offer(incident) is True
    hid = handoff.create(conn, incident)
    assert handoff.create(conn, incident) == hid
    assert len(handoff.pending(conn)) == 1
    assert handoff.claim(conn, hid, "local-sases") is True
    assert handoff.claim(conn, hid, "other") is False
    assert handoff.finish(conn, hid, "succeeded") is True
    assert handoff.pending(conn) == []
    conn.close()


def test_handoff_dedupe_steps():
    from agi.local_handoff import _dedupe
    steps = [{"tool": "fs.read", "args": {"path": "a"}},
             {"tool": "fs.read", "args": {"path": "a"}},
             {"tool": "fs.read", "args": {"path": "b"}}]
    assert len(_dedupe(steps)) == 2
