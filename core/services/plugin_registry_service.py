"""Built-in plugin view over the file-based plugin registry."""
from __future__ import annotations

from core.services import plugin_registry


def _normalize(item: dict) -> dict:
    try:
        manifest = plugin_registry.get_manifest(item["id"])
    except Exception:
        manifest = {}
    return {
        "plugin_id": item["id"],
        "name": item.get("name") or item["id"],
        "version": item.get("version") or "",
        "node_types": manifest.get("node_types") or [],
        "panels": manifest.get("panels") or [],
        "enabled": bool(item.get("enabled")),
        "type": item.get("type") or "",
        "installed_at": item.get("installed_at") or "",
    }


def list_plugins() -> list[dict]:
    items = [_normalize(x) for x in plugin_registry.list_plugins()]
    media = next((x for x in items if x["plugin_id"] == "sases.media"), None)
    if media and not media["enabled"]:
        try:
            plugin_registry.set_enabled("sases.media", True)
            media["enabled"] = True
        except Exception:
            pass
    return items


def set_enabled(plugin_id: str, enabled: bool) -> dict:
    plugin_registry.set_enabled(plugin_id, enabled)
    return _normalize(plugin_registry.get_plugin(plugin_id))
