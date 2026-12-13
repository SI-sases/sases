"""Bounded node-editor / wisdom / sub-AGI context for the main AGI."""
from __future__ import annotations

import json
from core.db import db_cursor


def _owner_sases_id(user_id: int) -> str:
    with db_cursor() as cur:
        cur.execute("SELECT sases_id FROM users WHERE id=?", (int(user_id),))
        row = cur.fetchone()
    return str(row["sases_id"]) if row else ""


def build(user_id: int, conversation_id: int | None = None, limit: int = 5) -> str:
    owner = _owner_sases_id(user_id)
    if not owner:
        return ""
    lines = []
    try:
        with db_cursor() as cur:
            cur.execute("SELECT graph_uid,name,status,version,graph_json,updated_at FROM node_graphs WHERE owner_sases_id=? ORDER BY updated_at DESC LIMIT ?", (owner, int(limit)))
            rows = cur.fetchall()
        for r in rows:
            try:
                g = json.loads(r["graph_json"] or "{}")
                nodes = len(g.get("nodes") or [])
                edges = len(g.get("edges") or [])
            except Exception:
                nodes = edges = 0
            extra = ""
            try:
                with db_cursor() as c2:
                    c2.execute("SELECT run_id,status,parent_run_id,finished_at FROM node_graph_runs WHERE graph_uid=? ORDER BY id DESC LIMIT 1", (r["graph_uid"],))
                    rr = c2.fetchone()
                    if rr:
                        extra += " run=%s/%s" % (rr["run_id"], rr["status"])
                    c2.execute("SELECT COUNT(*) FROM agent_incidents WHERE parent_run_id=? AND status='failed'", (r["graph_uid"],))
                    fc = int(c2.fetchone()[0] or 0)
                    if fc:
                        extra += " failures=%s" % fc
            except Exception:
                pass
            lines.append("- 图 %s %s status=%s v%s nodes=%s edges=%s%s" % (r["graph_uid"], r["name"], r["status"], r["version"], nodes, edges, extra))
    except Exception:
        pass
    try:
        with db_cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM scene_objects WHERE owner_sases_id=?", (owner,))
            scene_count = int(cur.fetchone()[0] or 0)
            cur.execute("SELECT COUNT(*) FROM scene_objects WHERE owner_sases_id=? AND visible_in_wisdom=1", (owner,))
            visible_count = int(cur.fetchone()[0] or 0)
        lines.append("- 智维空间：对象 %s，可见 %s" % (scene_count, visible_count))
    except Exception:
        pass
    try:
        with db_cursor() as cur:
            cur.execute("SELECT run_id,status,goal FROM supervisor_runs WHERE user_id=? ORDER BY id DESC LIMIT 5", (int(user_id),))
            rows = cur.fetchall()
        for r in rows:
            lines.append("- 子 AGI run=%s status=%s goal=%s" % (r["run_id"], r["status"], str(r["goal"] or "")[:80]))
    except Exception:
        pass
    try:
        with db_cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM agent_incidents i JOIN node_graphs g ON i.parent_run_id=g.graph_uid WHERE i.status='failed' AND g.owner_sases_id=?", (owner,))
            n = int(cur.fetchone()[0] or 0)
        if n:
            lines.append("- 未处理节点/子 AGI 失败：%s" % n)
    except Exception:
        pass
    try:
        with db_cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM feedback_inbox WHERE status='unread'")
            n = int(cur.fetchone()[0] or 0)
        if n:
            lines.append("- 未读反馈：%s" % n)
    except Exception:
        pass
    if not lines:
        return ""
    return "【主 AGI 运行时上下文】\n" + "\n".join(lines)
