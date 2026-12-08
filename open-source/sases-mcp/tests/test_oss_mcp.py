import importlib.util
from pathlib import Path


def test_oss_tools_exclude_business_campaign_tools():
    path = Path(__file__).resolve().parents[1] / "mcp_server.py"
    spec = importlib.util.spec_from_file_location("oss_mcp", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    names = {tool["name"] for tool in module.TOOLS}
    assert "sases_health" in names
    assert "sases_run_status" in names
    assert "sases_list_campaigns" not in names
    assert "sases_create_campaign" not in names
    assert len(names) == 11
