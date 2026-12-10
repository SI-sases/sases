from core.services.agent_loop import _tool_schemas


def test_tool_tier_default_is_all(monkeypatch):
    monkeypatch.delenv("SASES_TOOL_TIER", raising=False)
    all_schemas = _tool_schemas(None, mode="fast")
    assert isinstance(all_schemas, list)


def test_tool_tier_core_is_smaller(monkeypatch):
    monkeypatch.delenv("SASES_TOOL_TIER", raising=False)
    all_schemas = _tool_schemas(None, mode="fast")
    monkeypatch.setenv("SASES_TOOL_TIER", "core")
    core_schemas = _tool_schemas(None, mode="fast")
    assert len(core_schemas) <= len(all_schemas)
    names = {s.get("function", {}).get("name") for s in core_schemas}
    assert "file_read" in names
