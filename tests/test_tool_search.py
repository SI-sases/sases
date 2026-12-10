from agi.tools import build_default_registry


def test_tool_search_returns_visible_tools():
    reg = build_default_registry()
    out = reg.invoke("main", "tool.search", {"query": "filesystem", "limit": 5})
    assert out["ok"] is True
    assert isinstance(out["tools"], list)


def test_tool_describe_returns_schema():
    reg = build_default_registry()
    out = reg.invoke("main", "tool.describe", {"name": "fs"})
    assert out["ok"] is True
    assert out["name"] == "fs"
    assert isinstance(out["input_schema"], dict)


def test_tool_describe_unknown_is_structured():
    reg = build_default_registry()
    out = reg.invoke("main", "tool.describe", {"name": "no.such.tool"})
    assert out["ok"] is False
    assert out["error_code"] == "E_TOOL_NOT_FOUND"
