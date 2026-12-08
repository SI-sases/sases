#!/usr/bin/env python3
"""Minimal MCP stdio server for SASES Control.

Protocol: JSON-RPC 2.0 over stdin/stdout.
Configure SASES_HQ_URL and SASES_HQ_TOKEN (or SASES_LINK_TOKEN).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import httpx

HQ = os.environ.get("SASES_HQ_URL", "http://127.0.0.1:8001").rstrip("/")
TOKEN = os.environ.get("SASES_HQ_TOKEN", "")
LINK = os.environ.get("SASES_LINK_TOKEN", "")
PROTOCOL = "2024-11-05"

try:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import mcp_audit
except Exception:
    mcp_audit = None


def headers() -> dict:
    h = {"Content-Type": "application/json"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    elif LINK:
        h["X-SASES-Link-Token"] = LINK
    return h


def call(method: str, path: str, body: dict | None = None, params: dict | None = None) -> dict:
    with httpx.Client(base_url=HQ, headers=headers(), timeout=20, trust_env=False) as c:
        r = c.request(method, path, json=body, params=params)
    return {"status": r.status_code, "body": r.text}


TOOLS = [
    {
        "name": "sases_list_campaigns",
        "description": "List SASES HQ campaigns.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "sases_create_campaign",
        "description": "Create a campaign. Approval is required before dispatch.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "region": {"type": "string", "default": "cn"},
                "platforms": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string"},
                "body": {"type": "string"},
            },
            "required": ["name", "platforms", "body"],
        },
    },
    {
        "name": "sases_approve_campaign",
        "description": "Approve a campaign and queue its tasks.",
        "inputSchema": {
            "type": "object",
            "properties": {"campaign_id": {"type": "integer"}},
            "required": ["campaign_id"],
        },
    },
    {
        "name": "sases_list_tasks",
        "description": "List HQ tasks, optionally filtered by status.",
        "inputSchema": {"type": "object", "properties": {"status": {"type": "string"}}},
    },
    {
        "name": "sases_health",
        "description": "Read-only SASES health snapshot.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "sases_version",
        "description": "Read-only SASES build/schema version.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "sases_feedback_list",
        "description": "Read-only feedback inbox (requires a user token).",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "default": 20, "minimum": 1, "maximum": 100}},
        },
    },
    {
        "name": "sases_recent_runs",
        "description": "Read-only recent runs for one conversation (requires a user token).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversation_id": {"type": "integer"},
                "limit": {"type": "integer", "default": 10, "minimum": 1, "maximum": 50},
            },
            "required": ["conversation_id"],
        },
    },
    {
        "name": "sases_approvals_list",
        "description": "Read-only pending approvals (requires a user token).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "sases_approval_decide",
        "description": "Decide one approval. High risk; requires a user token and explicit choice.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {"type": "integer"},
                "step_id": {"type": "string"},
                "decision": {"type": "string", "enum": ["allow", "deny"]},
                "scope": {"type": "string", "enum": ["once", "session"], "default": "once"},
                "reason": {"type": "string"},
            },
            "required": ["run_id", "step_id", "decision"],
        },
    },
    {
        "name": "sases_run_cancel",
        "description": "Cancel one run (requires a user token).",
        "inputSchema": {
            "type": "object",
            "properties": {"run_id": {"type": "integer"}},
            "required": ["run_id"],
        },
    },
    {
        "name": "sases_run_pause",
        "description": "Pause one run (requires a user token).",
        "inputSchema": {
            "type": "object",
            "properties": {"run_id": {"type": "integer"}},
            "required": ["run_id"],
        },
    },
    {
        "name": "sases_run_resume",
        "description": "Resume one paused run (requires a user token).",
        "inputSchema": {
            "type": "object",
            "properties": {"run_id": {"type": "integer"}},
            "required": ["run_id"],
        },
    },
    {
        "name": "sases_task_create",
        "description": "Create a proposed run. It is not executed until reviewed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversation_id": {"type": "integer"},
                "supervisor_id": {"type": "string"},
                "goal": {"type": "string"},
            },
            "required": ["conversation_id", "supervisor_id", "goal"],
        },
    },
    {
        "name": "sases_run_status",
        "description": "Read-only status for one run (requires a user token).",
        "inputSchema": {
            "type": "object",
            "properties": {"run_id": {"type": "integer"}},
            "required": ["run_id"],
        },
    },
]


# Open-source release excludes HQ campaign/task business tools.
OSS_EXCLUDED_TOOLS = {
    "sases_list_campaigns",
    "sases_create_campaign",
    "sases_approve_campaign",
    "sases_list_tasks",
}
TOOLS = [tool for tool in TOOLS if tool["name"] not in OSS_EXCLUDED_TOOLS]


def tool_call(name: str, args: dict) -> dict:
    if name in OSS_EXCLUDED_TOOLS:
        return {"status": 403, "body": json.dumps({"error": "tool not included in open-source release"})}
    if name == "sases_list_campaigns":
        return call("GET", "/hq/campaigns")
    if name == "sases_create_campaign":
        return call("POST", "/hq/campaigns", {
            "name": args["name"],
            "region": args.get("region", "cn"),
            "platforms": args["platforms"],
            "content": {"title": args.get("title", ""), "body": args["body"]},
        })
    if name == "sases_approve_campaign":
        return call("POST", f"/hq/campaigns/{int(args['campaign_id'])}/approve")
    if name == "sases_list_tasks":
        return call("GET", "/hq/tasks", params={"status": args.get("status")} if args.get("status") else None)
    if name == "sases_health":
        return call("GET", "/health")
    if name == "sases_version":
        return call("GET", "/version")
    if name == "sases_feedback_list":
        return call("GET", "/agi/feedback/inbox", params={"limit": int(args.get("limit", 20))})
    if name == "sases_recent_runs":
        if not args.get("conversation_id"):
            return {"status": 400, "body": json.dumps({"error": "conversation_id required"})}
        return call("GET", "/supervisor/runs/recent", params={
            "conversation_id": int(args["conversation_id"]),
            "limit": int(args.get("limit", 10)),
        })
    if name == "sases_approvals_list":
        return call("GET", "/supervisor/approvals")
    if name == "sases_approval_decide":
        decision = str(args.get("decision") or "")
        if decision not in ("allow", "deny"):
            return {"status": 400, "body": json.dumps({"error": "decision must be allow or deny"})}
        scope = str(args.get("scope") or "once")
        if scope not in ("once", "session"):
            scope = "once"
        return call("POST", "/supervisor/runs/%d/approve" % int(args["run_id"]), {
            "step_id": str(args["step_id"]),
            "decision": decision,
            "scope": scope,
            "reason": str(args.get("reason") or ""),
        })
    if name in ("sases_run_cancel", "sases_run_pause", "sases_run_resume"):
        action = name.rsplit("_", 1)[-1]
        return call("POST", "/supervisor/runs/%d/%s" % (int(args["run_id"]), action))
    if name == "sases_task_create":
        if not args.get("goal"):
            return {"status": 400, "body": json.dumps({"error": "goal required"})}
        return call("POST", "/supervisor/propose", {
            "conversation_id": int(args["conversation_id"]),
            "supervisor_id": str(args["supervisor_id"]),
            "goal": str(args["goal"]),
        })
    if name == "sases_run_status":
        return call("GET", "/supervisor/runs/%d" % int(args["run_id"]))
    return {"status": 404, "body": json.dumps({"error": "unknown tool"})}


def list_resource_templates() -> list[dict]:
    return [{
        "uriTemplate": "sases://runs/{run_id}",
        "name": "SASES run",
        "description": "Read-only status for one run.",
        "mimeType": "application/json",
    }]


def read_resource(uri: str) -> dict:
    import re
    m = re.match(r"^sases://runs/(\d+)$", str(uri or ""))
    if not m:
        raise ValueError("unsupported resource: " + str(uri))
    run_id = int(m.group(1))
    result = call("GET", "/supervisor/runs/%d" % run_id)
    return {"contents": [{
        "uri": "sases://runs/%d" % run_id,
        "mimeType": "application/json",
        "text": result.get("body", "{}"),
    }]}


def reply(msg_id, result=None, error=None) -> None:
    payload = {"jsonrpc": "2.0", "id": msg_id}
    if error is not None:
        payload["error"] = {"code": -32603, "message": str(error)}
    else:
        payload["result"] = result
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            continue
        method = request.get("method")
        msg_id = request.get("id")
        if method == "initialize":
            reply(msg_id, {
                "protocolVersion": PROTOCOL,
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "sases-control", "version": "1.0.0"},
            })
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            reply(msg_id, {"tools": TOOLS})
        elif method == "tools/call":
            params = request.get("params") or {}
            _started = time.time()
            _tool = str(params.get("name", ""))
            _args = params.get("arguments") or {}
            try:
                result = tool_call(_tool, _args)
                reply(msg_id, {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]})
                if mcp_audit:
                    mcp_audit.record("stdio", method, _tool, _args, True, "", int((time.time() - _started) * 1000))
            except Exception as exc:
                reply(msg_id, error=f"{type(exc).__name__}: {exc}")
                if mcp_audit:
                    mcp_audit.record("stdio", method, _tool, _args, False, str(exc), int((time.time() - _started) * 1000))
        elif method == "resources/templates/list":
            reply(msg_id, {"resourceTemplates": list_resource_templates()})
        elif method == "resources/list":
            reply(msg_id, {"resources": []})
        elif method == "resources/read":
            params = request.get("params") or {}
            try:
                reply(msg_id, read_resource(str(params.get("uri") or "")))
            except Exception as exc:
                reply(msg_id, error=f"{type(exc).__name__}: {exc}")
        elif msg_id is not None:
            reply(msg_id, error=f"unknown method: {method}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
