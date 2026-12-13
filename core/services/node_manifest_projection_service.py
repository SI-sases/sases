"""Project published node assets into the legacy node_manifests read model."""
from __future__ import annotations

import json
import time
from core.db import db_cursor
from core.services import node_asset_store


def _graph_uid(node_uid: str) -> str:
    parts = str(node_uid or "").split(".")
    return parts[2] if len(parts) >= 3 else ""


def project_asset(asset: dict) -> bool:
    node_uid = str(asset.get("node_uid") or "")
    owner = str(asset.get("owner_sases_id") or "")
    if not node_uid or not owner or not asset.get("published"):
        return False
    graph_uid = _graph_uid(node_uid)
    manifest = {}
    try:
        from core.services import node_workspace_service
        path = node_workspace_service.user_dir(owner) / "published" / (graph_uid + ".json")
        if path.is_file():
            manifest = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        manifest = {}
    if not manifest:
        manifest = {"node_uid": node_uid, "owner_sases_id": owner, "graph_uid": graph_uid,
                    "title": asset.get("title", node_uid), "node_type": asset.get("node_type", "user"),
                    "version": int(asset.get("version") or 1), "content_hash": asset.get("content_hash", ""),
                    "availability": asset.get("availability", "local"), "visibility": asset.get("visibility", "public")}
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with db_cursor(commit=True) as cur:
        cur.execute("""INSERT INTO node_manifests(node_uid,owner_sases_id,graph_uid,title,node_type,version,content_hash,availability,visibility,manifest_json,published_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(node_uid) DO UPDATE SET title=excluded.title,version=excluded.version,
            content_hash=excluded.content_hash,availability=excluded.availability,visibility=excluded.visibility,manifest_json=excluded.manifest_json,updated_at=excluded.updated_at""",
            (node_uid, owner, graph_uid, str(manifest.get("title") or node_uid), str(manifest.get("node_type") or "user"),
             int(manifest.get("version") or 1), str(manifest.get("content_hash") or ""), str(manifest.get("availability") or "local"),
             str(manifest.get("visibility") or "public"), json.dumps(manifest, ensure_ascii=False), now, now))
    return True


def project_owner(owner: str) -> int:
    count = 0
    for asset in node_asset_store.list_for(owner):
        if project_asset(asset):
            count += 1
    return count
