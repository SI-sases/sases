"""Run a node graph from the main AGI with automatic parent binding."""
import asyncio


def run(params):
    graph_uid = str(params.get("graph_uid") or "").strip()
    if not graph_uid:
        return {"success": False, "error": "graph_uid required"}
    try:
        from core.services.run_context import get_current
        ctx = get_current() or {}
        user_id = int(ctx.get("user_id") or 0)
        conversation_id = ctx.get("conversation_id")
        parent_run_id = str(ctx.get("run_id") or "")
        if not user_id:
            return {"success": False, "error": "no user context"}
        from core.db import db_cursor
        with db_cursor() as cur:
            cur.execute("SELECT sases_id FROM users WHERE id=?", (user_id,))
            row = cur.fetchone()
        owner = str(row["sases_id"]) if row else ""
        if not owner:
            return {"success": False, "error": "owner not found"}
        from core.services import node_graph_run_service
        result = asyncio.run(node_graph_run_service.run(
            user_id, owner, graph_uid, False, bool(params.get("approve", False)),
            float(params.get("max_cost") or 0), parent_run_id, conversation_id))
        return {"success": True, **result}
    except Exception as exc:
        return {"success": False, "error": str(exc)[:800]}
