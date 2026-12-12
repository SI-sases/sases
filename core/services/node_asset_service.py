"""Unified read model for catalog, manifests, and trust."""
from __future__ import annotations

from core.services import node_catalog_service, node_workspace_service


def list_assets(owner_sases_id: str) -> list[dict]:
    catalog = node_catalog_service.list_nodes(owner_sases_id)
    try:
        manifests = {m.get("node_uid"): m for m in node_workspace_service.list_manifests(owner_sases_id)}
    except Exception:
        manifests = {}
    out = []
    for n in catalog:
        uid = n.get("node_uid")
        m = manifests.get(uid) or {}
        out.append({
            "node_uid": uid, "title": n.get("title", ""), "scope": n.get("scope", ""),
            "owner_sases_id": n.get("owner_sases_id", ""), "version": n.get("version", 1),
            "visibility": (m.get("visibility") or "private") if m else "private",
            "content_hash": m.get("content_hash", ""),
            "signature": (m.get("manifest") or {}).get("signature", ""),
            "availability": m.get("availability", "local"),
            "published": bool(m),
        })
    return out


def get_asset(owner_sases_id: str, node_uid: str) -> dict | None:
    for a in list_assets(owner_sases_id):
        if a.get("node_uid") == node_uid:
            return a
    return None
