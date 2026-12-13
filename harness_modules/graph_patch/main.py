"""Apply explicit graph ops for the main AGI."""
import json
from core.services.run_context import get_current


def run(params):
    uid = str(params.get("graph_uid") or "").strip()
    if not uid:
        return {"success": False, "error": "graph_uid required"}
    ops = params.get("ops")
    if isinstance(ops, str):
        try: ops = json.loads(ops)
        except Exception: return {"success": False, "error": "ops must be JSON"}
    if not isinstance(ops, list) or not ops:
        return {"success": False, "error": "ops required"}
    try:
        ctx = get_current() or {}; user_id = int(ctx.get("user_id") or 0)
        from core.db import db_cursor
        with db_cursor() as cur:
            cur.execute("SELECT sases_id FROM users WHERE id=?", (user_id,)); row = cur.fetchone()
        owner = str(row["sases_id"]) if row else ""
        from core.services import node_graph_service
        g = node_graph_service.get_graph(owner, uid)
        if not g:
            return {"success": False, "error": "graph not found"}
        version = int(params.get("base_version") or g.get("version") or 1)
        out = node_graph_service.apply_patch(owner, uid, version, ops)
        return {"success": True, "graph_uid": uid, "version": out.get("version"), "graph": out.get("graph")}
    except Exception as exc:
        return {"success": False, "error": str(exc)[:500]}
