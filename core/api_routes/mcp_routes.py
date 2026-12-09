"""MCP client API for SASES (stdio MVP, disabled by default)."""
from __future__ import annotations

import json
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel

from core.auth_service import SECRET_KEY
from core.services import mcp_client
from core.sases_link import store as link_store

router = APIRouter(prefix="/mcp", tags=["mcp"])
security = HTTPBearer(auto_error=False)


def _user(credentials: HTTPAuthorizationCredentials | None = Depends(security)) -> int:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"])
        return int(payload.get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


def _require_enabled() -> None:
    if os.environ.get("SASES_MCP_ALLOW", "1") not in ("1", "true", "yes"):
        raise HTTPException(status_code=403, detail="MCP client disabled; set SASES_MCP_ALLOW=1")


class ServerBody(BaseModel):
    name: str
    command: str
    args: list[str] = []
    env: dict = {}


class CallBody(BaseModel):
    server_id: int
    tool: str
    arguments: dict = {}


@router.get("/servers")
def servers(_: int = Depends(_user)):
    _require_enabled()
    return {"servers": mcp_client.list_servers()}


@router.post("/servers")
def add_server(body: ServerBody, _: int = Depends(_user)):
    _require_enabled()
    try:
        return mcp_client.add_server(body.name, body.command, body.args, body.env)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/servers/{server_id}")
def delete_server(server_id: int, _: int = Depends(_user)):
    _require_enabled()
    mcp_client.remove_server(server_id)
    return {"ok": True}


@router.post("/servers/{server_id}/test")
def test_server(server_id: int, _: int = Depends(_user)):
    _require_enabled()
    try:
        return mcp_client.test_server(server_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/servers/{server_id}/tools")
def tools(server_id: int, _: int = Depends(_user)):
    _require_enabled()
    try:
        return {"tools": mcp_client.list_tools(server_id)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/call")
def call(body: CallBody, _: int = Depends(_user)):
    _require_enabled()
    try:
        return mcp_client.call_tool(body.server_id, body.tool, body.arguments)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------------------------------------------------------------------
# MCP server endpoint (JSON-RPC 2.0 over HTTP)
# SASES acts as an MCP server; A can submit a task to node B through Link.
# ---------------------------------------------------------------------------

_TOOLS = [
    {
        "name": "sases.task.submit",
        "description": "Submit a goal to a remote SASES node main AGI.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_node": {"type": "string"},
                "goal": {"type": "string"},
                "target_agi": {"type": "string", "default": "__main_agi__"},
                "max_steps": {"type": "integer", "default": 8},
                "conversation_id": {"type": "integer", "default": 0},
                "user_id": {"type": "integer"},
                "idempotency_key": {"type": "string"}
            },
            "required": ["target_node", "goal"]
        }
    },
    {
        "name": "sases.task.status",
        "description": "Read status/result of a previously submitted SASES task.",
        "inputSchema": {
            "type": "object",
            "properties": {"task_id": {"type": "string"}},
            "required": ["task_id"]
        }
    },
    {
        "name": "sases.node.status",
        "description": "List known SASES Link peers.",
        "inputSchema": {"type": "object", "properties": {}}
    }
]


def _rpc_result(req_id, result):
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _local_node():
    return os.environ.get("SASES_NODE_ID") or "local"


@router.post("/rpc")
async def mcp_rpc(body: dict, user_id: int = Depends(_user)):
    """Minimal MCP server: initialize, tools/list, tools/call."""
    req_id = body.get("id")
    method = body.get("method")
    params = body.get("params") or {}
    if method == "initialize":
        return _rpc_result(req_id, {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "sases-node", "version": "1.0"}
        })
    if method == "tools/list":
        return _rpc_result(req_id, {"tools": _TOOLS})
    if method == "ping":
        return _rpc_result(req_id, {})
    if method != "tools/call":
        return _rpc_error(req_id, -32601, "method not found")

    name = params.get("name") or ""
    args = params.get("arguments") or {}
    try:
        if name == "sases.node.status":
            return _rpc_result(req_id, {"content": [{"type": "text", "text": "ok"}],
                                        "structuredContent": {"peers": link_store.list_peers(),
                                                              "node_id": _local_node()}})
        if name == "sases.task.submit":
            target = str(args.get("target_node") or "").strip()
            goal = str(args.get("goal") or "").strip()
            if not target or not goal:
                return _rpc_error(req_id, -32602, "target_node and goal are required")
            payload = {
                "goal": goal,
                "user_id": int(args.get("user_id") or user_id),
                "conversation_id": int(args.get("conversation_id") or 0),
                "max_steps": int(args.get("max_steps") or 8),
            }
            idem = str(args.get("idempotency_key") or ("mcp-" + uuid.uuid4().hex))
            sent = link_store.enqueue(_local_node(), target, "main_agi_task", payload, idem, 300)
            return _rpc_result(req_id, {
                "content": [{"type": "text", "text": json.dumps(sent, ensure_ascii=False)}],
                "structuredContent": sent
            })
        if name == "sases.task.status":
            task_id = str(args.get("task_id") or "")
            for item in link_store.list_messages(None, 200):
                if str(item.get("msg_id")) == task_id:
                    return _rpc_result(req_id, {
                        "content": [{"type": "text", "text": json.dumps(item, ensure_ascii=False)}],
                        "structuredContent": item
                    })
            return _rpc_error(req_id, -32602, "task not found")
        return _rpc_error(req_id, -32601, "tool not found")
    except Exception as exc:
        return _rpc_error(req_id, -32603, str(exc))
