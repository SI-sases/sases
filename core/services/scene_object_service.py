"""Scene-object projection for graph nodes."""
from __future__ import annotations

import time
from core.db import db_cursor


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS scene_objects(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_sases_id TEXT NOT NULL,
            graph_uid TEXT NOT NULL,
            node_id TEXT NOT NULL,
            node_uid TEXT NOT NULL,
            layer_id TEXT NOT NULL DEFAULT 'default',
            x REAL NOT NULL DEFAULT 0,
            y REAL NOT NULL DEFAULT 0,
            z REAL NOT NULL DEFAULT 0,
            visible_in_wisdom INTEGER NOT NULL DEFAULT 1,
            visible_in_editor INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(owner_sases_id, graph_uid, node_id))""")


def sync_graph(owner: str, graph_uid: str, graph: dict) -> int:
    ensure_schema()
    nodes = (graph or {}).get("nodes") or []
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    ids = [str(n.get("id") or "") for n in nodes if isinstance(n, dict) and n.get("id")]
    with db_cursor(commit=True) as cur:
        if ids:
            placeholders = ",".join("?" for _ in ids)
            cur.execute(f"DELETE FROM scene_objects WHERE owner_sases_id=? AND graph_uid=? AND node_id NOT IN ({placeholders})", (owner, graph_uid, *ids))
        else:
            cur.execute("DELETE FROM scene_objects WHERE owner_sases_id=? AND graph_uid=?", (owner, graph_uid))
        for n in nodes:
            if not isinstance(n, dict) or not n.get("id"):
                continue
            cur.execute("""INSERT INTO scene_objects(owner_sases_id,graph_uid,node_id,node_uid,layer_id,x,y,z,visible_in_wisdom,visible_in_editor,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,1,1,?,?)
                ON CONFLICT(owner_sases_id,graph_uid,node_id) DO UPDATE SET
                node_uid=excluded.node_uid,x=excluded.x,y=excluded.y,z=excluded.z,updated_at=excluded.updated_at""",
                (owner, graph_uid, str(n["id"]), str(n.get("node_type") or ""), str(n.get("layer_id") or "default"),
                 float(n.get("x", 0) or 0), float(n.get("y", 0) or 0), float(n.get("z", 0) or 0), now, now))
    return len(ids)


def list_objects(owner: str, graph_uid: str = "", include_unpublished: bool = False) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        join = ""
        if not include_unpublished:
            join = "JOIN node_graphs g ON g.owner_sases_id=s.owner_sases_id AND g.graph_uid=s.graph_uid AND g.status='published' "
        if graph_uid:
            cur.execute(f"SELECT s.* FROM scene_objects s {join}WHERE s.owner_sases_id=? AND s.graph_uid=? ORDER BY s.id", (owner, graph_uid))
        else:
            cur.execute(f"SELECT s.* FROM scene_objects s {join}WHERE s.owner_sases_id=? ORDER BY s.id", (owner,))
        out = []
        for r in cur.fetchall():
            d = dict(r); d["visible_in_wisdom"] = bool(d["visible_in_wisdom"]); d["visible_in_editor"] = bool(d["visible_in_editor"]); out.append(d)
        return out


def set_visibility(owner: str, object_id: int, field: str, value: bool) -> dict:
    ensure_schema()
    if field not in ("visible_in_wisdom", "visible_in_editor"):
        raise ValueError("invalid field")
    with db_cursor(commit=True) as cur:
        cur.execute(f"UPDATE scene_objects SET {field}=?,updated_at=? WHERE id=? AND owner_sases_id=?", (1 if value else 0, time.strftime("%Y-%m-%dT%H:%M:%S"), int(object_id), owner))
        if cur.rowcount == 0:
            raise KeyError("object not found")
    with db_cursor() as cur:
        cur.execute("SELECT * FROM scene_objects WHERE id=?", (int(object_id),))
        r = cur.fetchone()
        if not r:
            raise KeyError("object not found")
        d = dict(r); d["visible_in_wisdom"] = bool(d["visible_in_wisdom"]); d["visible_in_editor"] = bool(d["visible_in_editor"]); return d


def delete_for_graph(owner: str, graph_uid: str) -> None:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM scene_objects WHERE owner_sases_id=? AND graph_uid=?", (owner, graph_uid))
