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
        for op in ops:
            if not isinstance(op, dict):
                continue
            if str(op.get("op")) == "add_node":
                if not op.get("id"):
                    op["id"] = op.get("node_id") or ""
                if not op.get("node_type"):
                    op["node_type"] = op.get("type") or op.get("node") or op.get("kind") or ""
                pos = op.get("position")
                if isinstance(pos, dict):
                    for axis in ("x", "y", "z"):
                        if axis not in op:
                            op[axis] = pos.get(axis, 0)
            elif str(op.get("op")) in ("connect", "disconnect"):
                if not op.get("from"):
                    op["from"] = op.get("source") or op.get("from_id") or ""
                if not op.get("to"):
                    op["to"] = op.get("target") or op.get("to_id") or ""
        existing = {str(n.get("id")) for n in (g.get("graph") or {}).get("nodes") or []}
        used = set(existing)
        mapping = {}
        import secrets
        for op in ops:
            if not isinstance(op, dict) or str(op.get("op")) != "add_node":
                continue
            oid = str(op.get("id") or "")
            if not oid or oid in used:
                base = oid or "node"
                nid = base + "_" + secrets.token_hex(2)
                while nid in used:
                    nid = base + "_" + secrets.token_hex(2)
                mapping[oid] = nid
                op["id"] = nid
                used.add(nid)
        for op in ops:
            if isinstance(op, dict):
                for key in ("id", "from", "to"):
                    val = op.get(key)
                    if val is not None and str(val) in mapping:
                        op[key] = mapping[str(val)]
        out = node_graph_service.apply_patch(owner, uid, version, ops)
        return {"success": True, "graph_uid": uid, "version": out.get("version"), "graph": out.get("graph")}
    except Exception as exc:
        return {"success": False, "error": str(exc)[:500]}
