from agi import mcp_bridge


def test_mcp_disabled_explicitly(monkeypatch):
    monkeypatch.setenv("SASES_MCP_ALLOW", "0")
    assert mcp_bridge.enabled() is False
    assert mcp_bridge.list_servers()["ok"] is False
