"""Bridge canonical tool names to existing harness modules.

Harness modules keep their own implementations; this adapter gives them stable
namespace.action names and the shared result envelope. It does not bypass the
registry's profile or approval checks.
"""
from __future__ import annotations

from typing import Any


def invoke(module_id: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        from core.tool_gateway import invoke_tool
        response = invoke_tool(module_id, dict(args or {}))
        result = getattr(response, "result", None)
        if isinstance(result, dict):
            if "ok" not in result:
                result = {**result, "ok": bool(getattr(response, "success", False))}
            return result
        return {
            "ok": bool(getattr(response, "success", False)),
            "result": result,
            "error": getattr(response, "error", "") or "",
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error_code": "E_HARNESS", "error": str(exc)[:500]}
