"""Queue publish writes while cluster is read-only."""
from __future__ import annotations

import json
import time

from core.db import db_cursor


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS readonly_writes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                method TEXT NOT NULL DEFAULT 'POST',
                path TEXT NOT NULL,
                body_json TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'pending',
                error TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                replayed_at TEXT NOT NULL DEFAULT ''
            )
        """)


def enqueue(user_id: int, method: str, path: str, body: dict | None = None) -> int:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO readonly_writes(user_id,method,path,body_json,status,created_at) VALUES(?,?,?,?,?,?)",
                    (int(user_id), method, path, json.dumps(body or {}, ensure_ascii=False), "pending", time.strftime("%Y-%m-%dT%H:%M:%S")))
        return int(cur.lastrowid)


def pending(limit: int = 100) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM readonly_writes WHERE status='pending' ORDER BY id LIMIT ?", (int(limit),))
        return [dict(r) for r in cur.fetchall()]


def replay_publish() -> dict:
    from core.services import node_workspace_service, node_graph_service, node_catalog_service, node_trust_service
    try:
        if node_trust_service.cluster_state().get("mode") != "normal":
            return {"done": 0, "failed": 0, "skipped": "cluster not normal"}
    except Exception:
        return {"done": 0, "failed": 0, "skipped": "cluster state unavailable"}
    done = 0
    failed = 0
    for row in pending():
        path = str(row.get("path") or "")
        body = json.loads(row.get("body_json") or "{}")
        if path == "/node-catalog":
            with db_cursor() as cur:
                cur.execute("SELECT sases_id FROM users WHERE id=?", (int(row["user_id"]),))
                u = cur.fetchone()
            if not u:
                continue
            try:
                node_catalog_service.create_user_node(str(u["sases_id"]), str(body.get("slug") or ""), str(body.get("title") or ""), str(body.get("description") or ""), body.get("config") or {})
                with db_cursor(commit=True) as cur:
                    cur.execute("UPDATE readonly_writes SET status='done',replayed_at=? WHERE id=?", (time.strftime("%Y-%m-%dT%H:%M:%S"), int(row["id"])))
                done += 1
            except Exception as exc:
                with db_cursor(commit=True) as cur:
                    cur.execute("UPDATE readonly_writes SET status='failed',error=?,replayed_at=? WHERE id=?", (str(exc)[:300], time.strftime("%Y-%m-%dT%H:%M:%S"), int(row["id"])))
                failed += 1
            continue
        if "/node-workspace/graphs/" not in path or not path.endswith("/publish"):
            continue
        graph_uid = path.split("/graphs/")[1].split("/")[0]
        with db_cursor() as cur:
            cur.execute("SELECT sases_id FROM users WHERE id=?", (int(row["user_id"]),))
            u = cur.fetchone()
        if not u:
            continue
        g = node_graph_service.get_graph(str(u["sases_id"]), graph_uid)
        if not g:
            with db_cursor(commit=True) as cur:
                cur.execute("UPDATE readonly_writes SET status='failed',error='graph missing',replayed_at=? WHERE id=?", (time.strftime("%Y-%m-%dT%H:%M:%S"), int(row["id"])))
            failed += 1
            continue
        try:
            node_workspace_service.publish_graph(str(u["sases_id"]), graph_uid, g.get("graph") or {}, g.get("name") or "", int(g.get("version") or 1), str(body.get("visibility") or "public"))
            with db_cursor(commit=True) as cur:
                cur.execute("UPDATE readonly_writes SET status='done',replayed_at=? WHERE id=?", (time.strftime("%Y-%m-%dT%H:%M:%S"), int(row["id"])))
            done += 1
        except Exception as exc:
            with db_cursor(commit=True) as cur:
                cur.execute("UPDATE readonly_writes SET status='failed',error=?,replayed_at=? WHERE id=?", (str(exc)[:300], time.strftime("%Y-%m-%dT%H:%M:%S"), int(row["id"])))
            failed += 1
    return {"done": done, "failed": failed}
