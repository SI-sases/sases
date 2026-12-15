"""Local-first node workspace. User content stays on the user's machine."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

SAFE_ID = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")


def root() -> Path:
    configured = (os.environ.get("SASES_NODE_WORKSPACE") or "").strip()
    base = Path(configured) if configured else (Path("data") / "node_workspace")
    return base.resolve()


def user_dir(sases_id: str) -> Path:
    if not SAFE_ID.match(sases_id or ""):
        raise ValueError("invalid sases_id")
    p = root() / sases_id
    p.mkdir(parents=True, exist_ok=True)
    (p / "graphs").mkdir(exist_ok=True)
    (p / "assets").mkdir(exist_ok=True)
    return p


def info(sases_id: str) -> dict:
    p = user_dir(sases_id)
    graphs = sorted(x.stem for x in (p / "graphs").glob("*.json"))
    return {"sases_id": sases_id, "path": str(p), "graphs": graphs}


def save_graph(sases_id: str, graph_uid: str, graph: dict, name: str = "", version: int = 1) -> dict:
    if not SAFE_ID.match(graph_uid or ""):
        raise ValueError("invalid graph_uid")
    p = user_dir(sases_id)
    path = p / "graphs" / (graph_uid + ".json")
    payload = {"graph_uid": graph_uid, "owner": sases_id, "name": name, "version": int(version), "graph": graph}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    manifest = {"graph_uid": graph_uid, "owner": sases_id, "name": name, "version": int(version), "file": str(path.name)}
    (p / "manifest.json").write_text(json.dumps({"graphs": [manifest]}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"path": str(path), "manifest": str(p / "manifest.json")}


def _ensure_manifest_table() -> None:
    from core.db import db_cursor
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS node_manifests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                node_uid TEXT UNIQUE NOT NULL,
                owner_sases_id TEXT NOT NULL,
                graph_uid TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                node_type TEXT NOT NULL DEFAULT 'user',
                version INTEGER NOT NULL DEFAULT 1,
                content_hash TEXT NOT NULL,
                availability TEXT NOT NULL DEFAULT 'local',
                visibility TEXT NOT NULL DEFAULT 'public',
                manifest_json TEXT NOT NULL DEFAULT '{}',
                published_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        try:
            cur.execute("ALTER TABLE node_manifests ADD COLUMN visibility TEXT NOT NULL DEFAULT 'public'")
        except Exception:
            pass


def _node_identity() -> tuple[str, str]:
    from core.services import node_identity_service
    from core.node import identity
    from pathlib import Path as _P
    ident = node_identity_service.ensure_identity(_P("."))
    node_id = str(ident.get("node_id") or "local")
    return node_id, identity.get_public_key_b64(node_id)


def _sign_manifest(manifest: dict) -> dict:
    from core.node import identity
    node_id, pub = _node_identity()
    body = json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode("utf-8")
    sig = identity.sign(node_id, body)
    return {**manifest, "node_id": node_id, "public_key": pub, "signature": sig}


def verify_manifest(manifest: dict) -> bool:
    if not manifest.get("signature") or not manifest.get("public_key"):
        return False
    from core.node import identity
    body = {k: v for k, v in manifest.items() if k not in ("signature", "public_key", "node_id")}
    raw = json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return identity.verify(str(manifest.get("public_key")), str(manifest.get("signature")), raw)


def publish_graph(sases_id: str, graph_uid: str, graph: dict, name: str = "", version: int = 1, visibility: str = "public", allowed_callers: list[str] | None = None) -> dict:
    _ensure_manifest_table()
    node_uid = "u." + sases_id + "." + graph_uid
    try:
        from core.services import node_catalog_service
        node_catalog_service.create_user_node(sases_id, graph_uid, name or node_uid)
    except Exception:
        pass
    payload = json.dumps(graph, ensure_ascii=False, sort_keys=True).encode("utf-8")
    content_hash = hashlib.sha256(payload).hexdigest()
    manifest_path = user_dir(sases_id) / "published"
    manifest_path.mkdir(exist_ok=True)
    manifest = {
        "node_uid": node_uid, "owner_sases_id": sases_id, "graph_uid": graph_uid,
        "title": name or node_uid, "node_type": "user", "version": int(version),
        "content_hash": content_hash, "availability": "local", "visibility": visibility,
    }
    if allowed_callers:
        manifest["allowed_callers"] = [str(item) for item in allowed_callers if str(item).strip()]
    manifest = _sign_manifest(manifest)
    (manifest_path / (graph_uid + ".json")).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    snapshot = {"graph_uid": graph_uid, "owner_sases_id": sases_id, "version": int(version),
                "content_hash": content_hash, "graph": graph}
    (manifest_path / f"{graph_uid}.v{int(version)}.graph.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    from core.db import db_cursor
    try:
        with db_cursor(commit=True) as cur:
            cur.execute("UPDATE node_graphs SET status='published',updated_at=? WHERE owner_sases_id=? AND graph_uid=?",
                        (time.strftime("%Y-%m-%dT%H:%M:%S"), sases_id, graph_uid))
    except Exception:
        pass
    try:
        from core.services import node_asset_store
        node_asset_store.upsert({"node_uid": node_uid, "owner_sases_id": sases_id, "scope": "user", "title": manifest["title"],
                                 "visibility": visibility, "version": int(version), "content_hash": content_hash,
                                 "signature": manifest.get("signature", ""), "availability": "local", "published": True})
        asset = node_asset_store.get(node_uid) or {}
        from core.services import node_manifest_projection_service
        node_manifest_projection_service.project_asset(asset)
    except Exception:
        pass
    try:
        from core.services import hive_event_service
        eid = "node_manifest:" + node_uid + ":" + str(int(version))
        hive_event_service.enqueue({"event_id": eid, "idempotency_key": eid, "origin_node": sases_id,
            "aggregate_type": "node_manifest", "aggregate_id": node_uid, "sequence": int(version),
            "payload": manifest})
    except Exception:
        pass
    try:
        from core import wisdom_directory_client
        wisdom_directory_client.publish_manifest(manifest)
    except Exception:
        pass
    return {"manifest": manifest, "path": str(manifest_path / (graph_uid + ".json"))}


def unpublish_graph(sases_id: str, graph_uid: str) -> dict:
    _ensure_manifest_table()
    node_uid = "u." + sases_id + "." + graph_uid
    from core.services import node_asset_store
    asset = node_asset_store.get(node_uid)
    if not asset or str(asset.get("owner_sases_id") or "") != sases_id:
        raise ValueError("node not found")
    node_asset_store.unpublish(node_uid)
    from core.db import db_cursor
    try:
        with db_cursor(commit=True) as cur:
            cur.execute("UPDATE node_graphs SET status='draft',updated_at=? WHERE owner_sases_id=? AND graph_uid=?",
                        (time.strftime("%Y-%m-%dT%H:%M:%S"), sases_id, graph_uid))
    except Exception:
        pass
    try:
        from core import wisdom_directory_client
        wisdom_directory_client.unpublish(node_uid)
    except Exception:
        pass
    return {"ok": True, "node_uid": node_uid, "status": "unpublished"}


def _published_snapshot(owner: str, graph_uid: str, version: int) -> dict | None:
    path = user_dir(owner) / "published" / f"{graph_uid}.v{int(version)}.graph.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    graph = data.get("graph") if isinstance(data, dict) else None
    return graph if isinstance(graph, dict) else None


def _graph_uid(node_uid: str) -> str:
    parts = str(node_uid or "").split(".")
    return parts[2] if len(parts) >= 3 else ""


def _asset_manifest(asset: dict) -> dict:
    node_uid = str(asset.get("node_uid") or "")
    owner = str(asset.get("owner_sases_id") or "")
    graph_uid = _graph_uid(node_uid)
    manifest = {}
    try:
        path = user_dir(owner) / "published" / (graph_uid + ".json")
        if path.is_file():
            manifest = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        manifest = {}
    if not manifest:
        manifest = {"node_uid": node_uid, "owner_sases_id": owner, "graph_uid": graph_uid,
                    "title": asset.get("title", node_uid), "node_type": asset.get("node_type", "user"),
                    "version": int(asset.get("version") or 1), "content_hash": asset.get("content_hash", ""),
                    "availability": asset.get("availability", "local"), "visibility": asset.get("visibility", "public")}
    return manifest


def _asset_row(asset: dict) -> dict:
    manifest = _asset_manifest(asset)
    return {"node_uid": asset.get("node_uid"), "owner_sases_id": asset.get("owner_sases_id", ""),
            "graph_uid": manifest.get("graph_uid") or _graph_uid(asset.get("node_uid", "")),
            "title": asset.get("title", manifest.get("title", "")), "node_type": asset.get("node_type", "user"),
            "version": int(asset.get("version") or 1), "content_hash": asset.get("content_hash", ""),
            "availability": asset.get("availability", "local"), "visibility": asset.get("visibility", "public"),
            "published_at": asset.get("updated_at", ""), "updated_at": asset.get("updated_at", ""),
            "manifest": manifest}


def list_manifests(sases_id: str) -> list[dict]:
    from core.services import node_asset_store
    rows = [a for a in node_asset_store.list_for(sases_id) if a.get("published") and a.get("owner_sases_id") == sases_id]
    return [_asset_row(a) for a in rows]


def recommend(sases_id: str, limit: int = 20) -> list[dict]:
    from core.services import node_asset_store
    rows = [a for a in node_asset_store.list_published() if str(a.get("owner_sases_id") or "") != sases_id]
    import random
    random.shuffle(rows)
    result = [_asset_row(a) for a in rows[:int(limit)]]
    try:
        from core import wisdom_directory_client
        for item in wisdom_directory_client.fetch_directory(limit):
            if not isinstance(item, dict) or str(item.get("owner_sases_id") or "") == sases_id:
                continue
            node_uid = str(item.get("node_uid") or "")
            if not node_uid or any(x.get("node_uid") == node_uid for x in result):
                continue
            manifest = item.get("manifest") if isinstance(item.get("manifest"), dict) else {}
            result.append({
                "node_uid": node_uid, "owner_sases_id": item.get("owner_sases_id", ""),
                "graph_uid": item.get("graph_uid", ""), "title": item.get("title", node_uid),
                "node_type": item.get("node_type", "user"), "version": int(item.get("version") or 1),
                "content_hash": item.get("content_hash", ""), "availability": "remote",
                "visibility": item.get("visibility", "public"), "published_at": item.get("updated_at", ""),
                "updated_at": item.get("updated_at", ""), "online": bool(item.get("online")),
                "manifest": manifest,
            })
            if len(result) >= int(limit):
                break
    except Exception:
        pass
    return result[:int(limit)]


def get_manifest(node_uid: str) -> dict | None:
    from core.services import node_asset_store
    asset = node_asset_store.get(node_uid)
    if not asset or not asset.get("published"):
        return None
    return _asset_row(asset)


def read_content(reader_sases_id: str, node_uid: str) -> dict:
    m = get_manifest(node_uid)
    if not m:
        raise KeyError("manifest not found")
    owner = str(m.get("owner_sases_id") or "")
    if not owner:
        raise KeyError("manifest owner missing")
    if reader_sases_id != owner and str(m.get("visibility") or "public") != "public":
        raise PermissionError("manifest is private")
    try:
        from core.services import market_order_service
        if reader_sases_id != owner and market_order_service.is_paid_node(node_uid) and not market_order_service.has_entitlement(reader_sases_id, node_uid):
            raise PermissionError("node purchase required")
    except PermissionError:
        raise
    except Exception:
        pass
    graph_uid = str(m.get("graph_uid") or "")
    snapshot = _published_snapshot(owner, graph_uid, int(m.get("version") or 1))
    if snapshot:
        return {"manifest": m, "graph": snapshot}
    from core.services import node_graph_service
    g = node_graph_service.get_graph(owner, graph_uid)
    if g:
        return {"manifest": m, "graph": g}
    try:
        import httpx
        from core import config as _cfg
        for peer in (_cfg.HIVE_PEERS or []):
            try:
                r = httpx.get(peer.rstrip("/") + "/node-workspace/public-content/" + node_uid, timeout=5, trust_env=False)
                if r.status_code == 200:
                    data = r.json()
                    if data.get("graph"):
                        return {"manifest": data.get("manifest") or m, "graph": data.get("graph")}
            except Exception:
                continue
    except Exception:
        pass
    raise KeyError("content unavailable on this node")


def read_public_content(node_uid: str) -> dict:
    m = get_manifest(node_uid)
    if not m:
        raise KeyError("manifest not found")
    if str(m.get("visibility") or "public") != "public":
        raise KeyError("manifest is private")
    try:
        from core.services import market_order_service
        if market_order_service.is_paid_node(node_uid):
            raise KeyError("paid content requires entitlement")
    except KeyError:
        raise
    except Exception:
        pass
    owner = str(m.get("owner_sases_id") or "")
    graph_uid = str(m.get("graph_uid") or "")
    snapshot = _published_snapshot(owner, graph_uid, int(m.get("version") or 1))
    if snapshot:
        return {"manifest": m, "graph": snapshot}
    from core.services import node_graph_service
    g = node_graph_service.get_graph(owner, graph_uid)
    if not g:
        raise KeyError("content unavailable")
    return {"manifest": m, "graph": g}


def apply_manifest(payload: dict) -> dict:
    _ensure_manifest_table()
    node_uid = str(payload.get("node_uid") or "")
    owner = str(payload.get("owner_sases_id") or "")
    if not node_uid or not owner:
        raise ValueError("invalid manifest")
    if payload.get("signature") and not verify_manifest(payload):
        raise ValueError("invalid manifest signature")
    from core.services import node_asset_store, node_manifest_projection_service
    old = node_asset_store.get(node_uid) or {}
    if old and str(old.get("owner_sases_id") or "") != owner:
        raise ValueError("manifest owner mismatch")
    node_asset_store.upsert({"node_uid": node_uid, "owner_sases_id": owner,
                             "scope": old.get("scope") or "user", "title": payload.get("title") or node_uid,
                             "visibility": payload.get("visibility") or "public",
                             "version": int(payload.get("version") or 1),
                             "content_hash": payload.get("content_hash") or "",
                             "signature": payload.get("signature") or "", "availability": "remote",
                             "published": True, "node_type": payload.get("node_type") or "user"})
    node_manifest_projection_service.project_asset(node_asset_store.get(node_uid) or {})
    return {"ok": True, "node_uid": node_uid}


def availability(node_uid: str) -> dict:
    try:
        m = get_manifest(node_uid)
    except KeyError:
        m = None
    if not m:
        try:
            from core import wisdom_directory_client
            for item in wisdom_directory_client.fetch_directory(200):
                if str(item.get("node_uid") or "") == node_uid:
                    return {"node_uid": node_uid, "online": bool(item.get("online")), "source": "wisdom"}
        except Exception:
            pass
        raise KeyError("manifest not found")
    if str(m.get("availability") or "") == "local":
        from core.services import node_graph_service
        g = node_graph_service.get_graph(str(m.get("owner_sases_id") or ""), str(m.get("graph_uid") or ""))
        return {"node_uid": node_uid, "online": bool(g), "source": "local"}
    try:
        import httpx
        from core import config as _cfg
        for peer in (_cfg.HIVE_PEERS or []):
            try:
                r = httpx.get(peer.rstrip("/") + "/node-workspace/public-content/" + node_uid, timeout=3, trust_env=False)
                if r.status_code == 200:
                    return {"node_uid": node_uid, "online": True, "source": peer}
            except Exception:
                continue
    except Exception:
        pass
    return {"node_uid": node_uid, "online": False, "source": "remote"}


def invoke_remote(node_uid: str, caller_sases_id: str, params: dict | None = None) -> dict:
    from core import wisdom_directory_client
    result = wisdom_directory_client.invoke(node_uid, caller_sases_id, params or {})
    if not result:
        raise ValueError("remote invocation unavailable")
    return result


def invocation_status(invocation_id: str) -> dict:
    from core import wisdom_directory_client
    result = wisdom_directory_client.get_invocation(invocation_id)
    if not result:
        raise KeyError("invocation not found")
    return result
