import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient


def _load():
    path = Path(__file__).resolve().parents[1] / "skills" / "sases-control" / "mcp_http.py"
    spec = importlib.util.spec_from_file_location("sases_mcp_http_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_http_health_and_tool_list():
    mcp_http = _load()
    client = TestClient(mcp_http.app)
    assert client.get("/health").json()["ok"] is True
    response = client.post("/mcp", json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {},
    })
    assert response.status_code == 200
    names = {tool["name"] for tool in response.json()["result"]["tools"]}
    assert "sases_health" in names
    assert "sases_task_create" in names
    assert len(names) == 15


def test_http_resource_template():
    mcp_http = _load()
    client = TestClient(mcp_http.app)
    response = client.post("/mcp", json={
        "jsonrpc": "2.0", "id": 2, "method": "resources/templates/list", "params": {},
    })
    assert response.status_code == 200
    assert response.json()["result"]["resourceTemplates"][0]["uriTemplate"] == "sases://runs/{run_id}"
