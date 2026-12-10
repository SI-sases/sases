"""Contract checks for the public SASES Control MCP surface.

This does not contact HQ. It guards names, schemas, and the approval language
that client examples and docs depend on.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "skills" / "sases-control" / "mcp_server.py"


def _server():
    spec = importlib.util.spec_from_file_location("sases_control_mcp", SERVER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_tools_are_documented_and_schema_is_object():
    mod = _server()
    tools = {t["name"]: t for t in mod.TOOLS}
    required = {
        "sases_list_campaigns",
        "sases_create_campaign",
        "sases_approve_campaign",
        "sases_list_tasks",
        "sases_health",
        "sases_version",
        "sases_task_create",
        "sases_run_status",
    }
    assert required <= set(tools)
    for name, tool in tools.items():
        assert tool["description"].strip(), name
        assert isinstance(tool["inputSchema"], dict), name
        assert tool["inputSchema"].get("type") == "object", name


def test_create_and_approve_are_separate():
    mod = _server()
    tools = {t["name"]: t for t in mod.TOOLS}
    assert "approval is required" in tools["sases_create_campaign"]["description"].lower()
    assert "queue its tasks" in tools["sases_approve_campaign"]["description"].lower()
    assert tools["sases_create_campaign"]["name"] != tools["sases_approve_campaign"]["name"]


def test_task_create_is_proposed_not_executed():
    mod = _server()
    tools = {t["name"]: t for t in mod.TOOLS}
    desc = tools["sases_task_create"]["description"].lower()
    assert "not executed" in desc or "proposed" in desc


def test_read_only_tools_do_not_require_write_arguments():
    mod = _server()
    tools = {t["name"]: t for t in mod.TOOLS}
    for name in ("sases_health", "sases_version", "sases_list_tasks", "sases_list_campaigns"):
        schema = tools[name]["inputSchema"]
        assert schema.get("required", []) == [] or "status" in schema.get("properties", {})


def test_no_literal_token_in_examples():
    text = (ROOT / "skills" / "sases-control" / "CLAUDE_MCP_EXAMPLE.md").read_text(encoding="utf-8")
    assert "SET_IN_LOCAL_CONFIG_ONLY" in text
    assert "sk-" not in text
    assert "ghp_" not in text
