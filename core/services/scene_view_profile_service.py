"""View profile policy for scene rendering."""
from __future__ import annotations

import json
import time
from core.db import db_cursor

DEFAULTS = {
    "wisdom_mobile": {"camera_mode": "single", "layer_mode": "flatten", "lod": "auto"},
    "editor_desktop": {"camera_mode": "multi", "layer_mode": "full", "lod": "high"},
}


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS scene_view_profiles(
            owner_sases_id TEXT NOT NULL, profile TEXT NOT NULL,
            camera_json TEXT NOT NULL DEFAULT '{}', layer_mode TEXT NOT NULL DEFAULT 'full',
            lod TEXT NOT NULL DEFAULT 'auto', updated_at TEXT NOT NULL,
            PRIMARY KEY(owner_sases_id,profile))""")


def get(owner: str, profile: str) -> dict:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM scene_view_profiles WHERE owner_sases_id=? AND profile=?", (owner, profile))
        r = cur.fetchone()
    if r:
        d = dict(r)
        try: d["camera"] = json.loads(d.pop("camera_json") or "{}")
        except Exception: d["camera"] = {}
        return d
    d = dict(DEFAULTS.get(profile) or DEFAULTS["editor_desktop"])
    d.update({"owner_sases_id": owner, "profile": profile, "camera": {}})
    return d


def put(owner: str, profile: str, camera: dict | None = None, layer_mode: str = "full", lod: str = "auto") -> dict:
    ensure_schema()
    if profile not in DEFAULTS and not profile.startswith("custom"):
        raise ValueError("unknown profile")
    with db_cursor(commit=True) as cur:
        cur.execute("""INSERT INTO scene_view_profiles(owner_sases_id,profile,camera_json,layer_mode,lod,updated_at)
            VALUES(?,?,?,?,?,?) ON CONFLICT(owner_sases_id,profile) DO UPDATE SET
            camera_json=excluded.camera_json,layer_mode=excluded.layer_mode,lod=excluded.lod,updated_at=excluded.updated_at""",
            (owner, profile, json.dumps(camera or {}, ensure_ascii=False), layer_mode, lod, time.strftime("%Y-%m-%dT%H:%M:%S")))
    return get(owner, profile)
