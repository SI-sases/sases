"""Unified tool execution: local, remote, quorum."""
from __future__ import annotations

from core.services import tool_policy


async def run(tool: str, params: dict | None, config: dict | None, approve: bool, task_id: str) -> dict:
    params = params or {}
    config = config or {}
    server_ids = list(config.get("tool_server_ids") or [])
    high_risk = bool(tool_policy.requires_approval(tool, params))
    if high_risk:
        from core.services import tool_server_service
        if len(server_ids) < 2:
            raise PermissionError("high-risk tool requires two tool servers")
        for sid in server_ids:
            srv = tool_server_service.get(sid)
            if not srv or srv.get("trust_level") == "untrusted":
                raise PermissionError("untrusted tool server")
    if server_ids:
        from core.services import tool_server_service
        q = int(config.get("quorum") or 2)
        if high_risk and q < 2:
            raise PermissionError("high-risk tool requires quorum >= 2")
        res = tool_server_service.invoke_quorum(server_ids, task_id, tool, params, q)
        return {"ok": True, "result": res.get("payload"), "servers": res.get("servers"), "mode": "quorum"}
    if high_risk:
        raise PermissionError("high-risk tool cannot run locally")
    if tool_policy.requires_approval(tool, params) and not approve:
        raise PermissionError("approval required for tool: " + tool)
    from core import tool_gateway
    res = await tool_gateway.invoke_tool_async(tool, params)
    ok = bool(getattr(res, "success", False))
    return {"ok": ok, "result": str(getattr(res, "result", ""))[:1000], "error": None if ok else str(getattr(res, "error", "failed"))[:300], "mode": "local"}
