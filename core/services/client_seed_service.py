"""Ship a small, versioned client seed without touching user data."""
from __future__ import annotations

import json
from pathlib import Path

from core.db import db_cursor

TABLE = "client_seed_items"


def _seed_path(root: Path) -> Path:
    return root / "data" / "client_seed.json"


def ensure_seed(root: Path) -> int:
    path = _seed_path(root)
    if not path.exists():
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return 0
    with db_cursor(commit=True) as cur:
        cur.execute(
            "CREATE TABLE IF NOT EXISTS client_seed_items ("
            "kind TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, "
            "version INTEGER NOT NULL DEFAULT 1, "
            "PRIMARY KEY (kind, key))"
        )
        inserted = 0
        for kind in ("prompts", "skills", "tool_manifests", "lessons", "policies"):
            items = data.get(kind) or []
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                key = str(item.get("key") or item.get("name") or "").strip()
                if not key:
                    continue
                cur.execute(
                    "INSERT OR IGNORE INTO client_seed_items(kind,key,value,version) VALUES (?,?,?,?)",
                    (kind, key, json.dumps(item, ensure_ascii=False), int(data.get("version") or 1)),
                )
                inserted += cur.rowcount
        return inserted
