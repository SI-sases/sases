"""Node catalog: official read-only nodes and user-owned nodes."""
from __future__ import annotations

import json
import re
import time
from typing import Any

from core.db import db_cursor

OFFICIAL = (
    ("si.yunchong", "云宠战役", "官方云宠节点"),
    ("si.task", "任务", "官方任务节点"),
    ("si.agent", "智能体", "官方智能体节点"),
    ("si.subagent", "子智能体", "官方子智能体节点"),
    ("si.tool", "工具", "官方工具节点"),
    ("si.credit", "积分", "官方积分节点"),
    ("si.knowledge", "知识库", "官方知识节点"),
    ("si.market", "市场", "官方市场节点"),
    ("si.user", "用户", "官方用户节点"),
    ("si.media.audio.load", "音频加载", "插件节点：音频加载"),
    ("si.media.audio.trim", "音频裁剪", "插件节点：音频裁剪"),
    ("si.media.video.load", "视频加载", "插件节点：视频加载"),
    ("si.media.video.export", "视频导出", "插件节点：视频导出"),
)
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS node_catalog (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                node_uid TEXT UNIQUE NOT NULL,
                owner_sases_id TEXT NOT NULL DEFAULT '',
                node_type TEXT NOT NULL DEFAULT 'user',
                scope TEXT NOT NULL DEFAULT 'user',
                title TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                version INTEGER NOT NULL DEFAULT 1,
                locked INTEGER NOT NULL DEFAULT 0,
                editable INTEGER NOT NULL DEFAULT 1,
                derived_from TEXT NOT NULL DEFAULT '',
                config_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        for uid, title, desc in OFFICIAL:
            cur.execute(
                "INSERT OR IGNORE INTO node_catalog(node_uid,owner_sases_id,node_type,scope,title,description,version,locked,editable,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (uid, "", "official", "official", title, desc, 1, 1, 0, _now(), _now()),
            )


def _row(r: Any) -> dict:
    d = dict(r)
    try:
        d["config"] = json.loads(d.pop("config_json", "{}") or "{}")
    except Exception:
        d["config"] = {}
    d["locked"] = bool(d.get("locked"))
    d["editable"] = bool(d.get("editable"))
    return d


FORCE_CATALOG = False


def _assets_primary() -> bool:
    import os
    if FORCE_CATALOG:
        return False
    return os.environ.get("SASES_NODE_ASSETS_PRIMARY", "1").lower() in ("1", "true", "yes")


def _asset_node(row: dict) -> dict:
    import json as _json
    try:
        config = _json.loads(row.get("config_json") or "{}")
    except Exception:
        config = {}
    return {"node_uid": row.get("node_uid"), "owner_sases_id": row.get("owner_sases_id", ""),
            "scope": row.get("scope", ""), "title": row.get("title", ""), "version": int(row.get("version") or 1),
            "node_type": row.get("node_type", ""), "config": config, "locked": bool(row.get("locked")),
            "editable": bool(row.get("editable", True)), "derived_from": row.get("derived_from", "")}


def list_nodes(owner_sases_id: str = "", include_official: bool = True) -> list[dict]:
    ensure_schema()
    if _assets_primary():
        try:
            from core.services import node_asset_store
            rows = node_asset_store.list_for(owner_sases_id)
            if rows:
                return [_asset_node(r) for r in rows]
        except Exception:
            pass
    with db_cursor() as cur:
        if include_official and owner_sases_id:
            cur.execute("SELECT * FROM node_catalog WHERE scope='official' OR owner_sases_id=? ORDER BY scope DESC, node_uid", (owner_sases_id,))
        elif owner_sases_id:
            cur.execute("SELECT * FROM node_catalog WHERE owner_sases_id=? ORDER BY node_uid", (owner_sases_id,))
        else:
            cur.execute("SELECT * FROM node_catalog WHERE scope='official' ORDER BY node_uid")
        return [_row(r) for r in cur.fetchall()]


def get_node(node_uid: str) -> dict | None:
    ensure_schema()
    if _assets_primary():
        try:
            from core.services import node_asset_store
            r = node_asset_store.get(node_uid)
            if r:
                return _asset_node(r)
        except Exception:
            pass
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_catalog WHERE node_uid=?", (node_uid,))
        r = cur.fetchone()
        return _row(r) if r else None


def create_user_node(owner_sases_id: str, slug: str, title: str = "", description: str = "", config: dict | None = None, derived_from: str = "") -> dict:
    ensure_schema()
    slug = (slug or "").strip().lower()
    if not SLUG_RE.match(slug):
        raise ValueError("invalid slug")
    if not owner_sases_id:
        raise ValueError("owner required")
    uid = f"u.{owner_sases_id}.{slug}"
    with db_cursor(commit=True) as cur:
        try:
            cur.execute(
                "INSERT INTO node_catalog(node_uid,owner_sases_id,node_type,scope,title,description,version,locked,editable,derived_from,config_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (uid, owner_sases_id, "user", "user", title or slug, description or "", 1, 0, 1, derived_from or "", json.dumps(config or {}, ensure_ascii=False), _now(), _now()),
            )
        except Exception as exc:
            raise ValueError("node already exists") from exc
    n = get_node(uid) or {}
    try:
        from core.services import node_asset_store
        node_asset_store.upsert({"node_uid": uid, "owner_sases_id": owner_sases_id, "scope": "user", "title": n.get("title", ""), "visibility": "private", "version": n.get("version", 1), "published": False, "node_type": "user", "config_json": json.dumps(n.get("config") or {}, ensure_ascii=False)})
    except Exception:
        pass
    return n


def update_user_node(owner_sases_id: str, node_uid: str, fields: dict) -> dict:
    n = get_node(node_uid)
    if not n:
        raise KeyError("not found")
    if n.get("scope") == "official" or n.get("locked") or not n.get("editable"):
        raise PermissionError("official node is read-only")
    if n.get("owner_sases_id") != owner_sases_id:
        raise PermissionError("not owner")
    title = str(fields.get("title", n.get("title") or ""))
    description = str(fields.get("description", n.get("description") or ""))
    config = fields.get("config", n.get("config") or {})
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE node_catalog SET title=?,description=?,config_json=?,version=version+1,updated_at=? WHERE node_uid=?",
                    (title, description, json.dumps(config, ensure_ascii=False), _now(), node_uid))
    n = get_node(node_uid) or {}
    try:
        from core.services import node_asset_store
        node_asset_store.upsert({"node_uid": node_uid, "owner_sases_id": owner_sases_id, "scope": "user", "title": n.get("title", ""), "visibility": "private", "version": n.get("version", 1), "published": False, "node_type": "user", "config_json": json.dumps(n.get("config") or {}, ensure_ascii=False)})
    except Exception:
        pass
    return n


def delete_user_node(owner_sases_id: str, node_uid: str) -> None:
    n = get_node(node_uid)
    if not n:
        raise KeyError("not found")
    if n.get("scope") == "official" or n.get("locked"):
        raise PermissionError("official node is read-only")
    if n.get("owner_sases_id") != owner_sases_id:
        raise PermissionError("not owner")
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM node_catalog WHERE node_uid=?", (node_uid,))
    try:
        from core.services import node_asset_store
        node_asset_store.delete(node_uid)
    except Exception:
        pass


def fork_official(owner_sases_id: str, source_uid: str, slug: str, title: str = "") -> dict:
    src = get_node(source_uid)
    if not src or src.get("scope") != "official":
        raise ValueError("official node required")
    return create_user_node(owner_sases_id, slug, title or (src.get("title", "") + " 副本"), src.get("description", ""), src.get("config") or {}, source_uid)


def create_external_node(owner_sases_id: str, kind: str, slug: str, title: str = "", endpoint: str = "", stake: float = 0) -> dict:
    from core.services import node_kind_service
    allowed = {k["name"]: k for k in node_kind_service.list_kinds()}
    if kind not in ("merchant", "game", "mini"):
        raise ValueError("invalid external kind")
    if not allowed.get(kind, {}).get("enabled"):
        raise ValueError("node kind disabled")
    slug = (slug or "").strip().lower()
    if not SLUG_RE.match(slug):
        raise ValueError("invalid slug")
    uid = kind + "." + owner_sases_id + "." + slug
    ensure_schema()
    with db_cursor(commit=True) as cur:
        try:
            cur.execute("INSERT INTO node_catalog(node_uid,owner_sases_id,node_type,scope,title,description,version,locked,editable,config_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (uid, owner_sases_id, kind, kind, title or slug, "", 1, 0, 1, json.dumps({"endpoint": endpoint}, ensure_ascii=False), _now(), _now()))
        except Exception as exc:
            raise ValueError("node already exists") from exc
    try:
        from core.services import node_asset_store
        published = not bool(allowed.get(kind, {}).get("requires_review"))
        node_asset_store.upsert({"node_uid": uid, "owner_sases_id": owner_sases_id, "scope": kind, "title": title or slug, "visibility": "public", "version": 1, "published": published, "node_type": kind, "config_json": json.dumps({"endpoint": endpoint}, ensure_ascii=False)})
    except Exception:
        pass
    if allowed.get(kind, {}).get("requires_stake"):
        try:
            if float(stake or 0) <= 0:
                raise ValueError("stake required")
            from core.services import credit_stake_service
            with db_cursor() as _cur:
                _cur.execute("SELECT id FROM users WHERE sases_id=?", (owner_sases_id,))
                _u = _cur.fetchone()
            if not _u:
                raise ValueError("owner not found")
            credit_stake_service.create(int(_u["id"]), float(stake), 30, uid, "external node stake")
        except Exception:
            with db_cursor(commit=True) as cur:
                cur.execute("DELETE FROM node_catalog WHERE node_uid=?", (uid,))
            try:
                from core.services import node_asset_store
                node_asset_store.delete(uid)
            except Exception:
                pass
            raise
    return get_node(uid) or {}
