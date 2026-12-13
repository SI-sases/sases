"""SASES plugin registry foundation."""
from __future__ import annotations

import json
import time
from core.db import db_cursor

DEFAULTS = {
    "sases.media": {
        "name": "音视频工具",
        "version": "0.1.0",
        "node_types": ["si.media.audio.load", "si.media.audio.trim", "si.media.video.load", "si.media.video.export"],
        "panels": ["media.preview"],
        "enabled": 1,
    },
}


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS plugin_registry(
            plugin_id TEXT PRIMARY KEY, name TEXT NOT NULL, version TEXT NOT NULL,
            node_types_json TEXT NOT NULL DEFAULT '[]', panels_json TEXT NOT NULL DEFAULT '[]',
            enabled INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL)""")
        for pid, d in DEFAULTS.items():
            cur.execute("INSERT OR IGNORE INTO plugin_registry(plugin_id,name,version,node_types_json,panels_json,enabled,updated_at) VALUES(?,?,?,?,?,?,?)",
                        (pid, d["name"], d["version"], json.dumps(d["node_types"]), json.dumps(d["panels"]), d["enabled"], time.strftime("%Y-%m-%dT%H:%M:%S")))


def list_plugins() -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM plugin_registry ORDER BY plugin_id")
        out = []
        for r in cur.fetchall():
            d = dict(r)
            d["node_types"] = json.loads(d.pop("node_types_json") or "[]")
            d["panels"] = json.loads(d.pop("panels_json") or "[]")
            d["enabled"] = bool(d["enabled"])
            out.append(d)
        return out


def set_enabled(plugin_id: str, enabled: bool) -> dict:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE plugin_registry SET enabled=?,updated_at=? WHERE plugin_id=?", (1 if enabled else 0, time.strftime("%Y-%m-%dT%H:%M:%S"), plugin_id))
        if cur.rowcount == 0:
            raise KeyError("plugin not found")
    for p in list_plugins():
        if p["plugin_id"] == plugin_id:
            return p
    raise KeyError("plugin not found")
