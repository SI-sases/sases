import uuid
from core.services import orchestrator_service as svc


def test_default_orchestrator():
    cid = 900000 + (int(uuid.uuid4().hex[:6], 16) % 9999)
    d = svc.get_session(cid)
    assert d["selected_agent_id"] == "__main_agi__"
    assert d["profile_version"] == 0


def test_select_orchestrator_roundtrip():
    cid = 910000 + (int(uuid.uuid4().hex[:6], 16) % 9999)
    out = svc.select_agent(cid, "agent_alpha", 3)
    assert out["selected_agent_id"] == "agent_alpha"
    assert out["profile_version"] == 3
    assert svc.get_session(cid)["selected_agent_id"] == "agent_alpha"
