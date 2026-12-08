"""Minimal Streamable-HTTP transport for the SASES MCP server.

This is intentionally small: JSON-RPC over POST /mcp, with optional Bearer
auth. It reuses the same tool registry as the stdio server so behavior does
not fork between transports.
"""
from __future__ import annotations

import importlib.util
import json
import os
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

_SERVER = Path(__file__).with_name("mcp_server.py")
_spec = importlib.util.spec_from_file_location("sases_mcp_server", _SERVER)
if _spec is None or _spec.loader is None:
    raise RuntimeError("cannot load mcp_server.py")
_mcp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mcp)

TOKEN = os.environ.get("SASES_MCP_HTTP_TOKEN", "").strip()
app = FastAPI(title="SASES MCP HTTP", version="0.1.0")


def _error(msg_id: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def _result(msg_id: Any, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


@app.get("/health")
async def health():
    return {"ok": True, "service": "sases-mcp-http", "tools": len(_mcp.TOOLS)}


@app.post("/mcp")
async def mcp(request: Request, authorization: str | None = Header(default=None)):
    if TOKEN:
        expected = "Bearer " + TOKEN
        if authorization != expected:
            raise HTTPException(status_code=401, detail="invalid MCP token")
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(_error(None, -32700, "parse error"), status_code=400)
    if not isinstance(body, dict):
        return JSONResponse(_error(None, -32600, "invalid request"), status_code=400)
    msg_id = body.get("id")
    method = body.get("method")
    if method == "initialize":
        return JSONResponse(_result(msg_id, {
            "protocolVersion": _mcp.PROTOCOL,
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": "sases-control-http", "version": "0.1.0"},
        }))
    if method == "notifications/initialized":
        return JSONResponse({})
    if method == "tools/list":
        return JSONResponse(_result(msg_id, {"tools": _mcp.TOOLS}))
    if method == "resources/templates/list":
        return JSONResponse(_result(msg_id, {"resourceTemplates": _mcp.list_resource_templates()}))
    if method == "resources/list":
        return JSONResponse(_result(msg_id, {"resources": []}))
    if method == "resources/read":
        params = body.get("params") or {}
        try:
            result = _mcp.read_resource(str(params.get("uri") or ""))
        except Exception as exc:
            return JSONResponse(_error(msg_id, -32603, f"{type(exc).__name__}: {exc}"))
        return JSONResponse(_result(msg_id, result))
    if method == "tools/call":
        params = body.get("params") or {}
        _started = time.time()
        _tool = str(params.get("name") or "")
        _args = params.get("arguments") or {}
        try:
            result = _mcp.tool_call(_tool, _args)
        except Exception as exc:
            if _mcp.mcp_audit:
                _mcp.mcp_audit.record("http", method, _tool, _args, False, str(exc), int((time.time() - _started) * 1000))
            return JSONResponse(_error(msg_id, -32603, f"{type(exc).__name__}: {exc}"))
        if _mcp.mcp_audit:
            _mcp.mcp_audit.record("http", method, _tool, _args, True, "", int((time.time() - _started) * 1000))
        return JSONResponse(_result(msg_id, {
            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
        }))
    return JSONResponse(_error(msg_id, -32601, "method not found"), status_code=404)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=os.environ.get("SASES_MCP_HTTP_HOST", "127.0.0.1"),
                port=int(os.environ.get("SASES_MCP_HTTP_PORT", "8098")))
