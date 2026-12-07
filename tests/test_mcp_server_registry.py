import importlib.util
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parents[1] / "skills" / "sases-control" / "mcp_server.py"
    spec = importlib.util.spec_from_file_location("sases_mcp_server_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_mcp_read_only_and_control_tools_are_registered():
    mcp = _load()
    names = {tool["name"] for tool in mcp.TOOLS}
    assert "sases_health" in names
    assert "sases_version" in names
    assert "sases_run_status" in names
    assert "sases_task_create" in names
    assert "sases_approval_decide" in names
    assert len(names) == 15


def test_mcp_run_resource_template():
    mcp = _load()
    templates = mcp.list_resource_templates()
    assert templates[0]["uriTemplate"] == "sases://runs/{run_id}"
