"""Versioned web-site adapters shipped with the client.

An adapter tells the browser agent how to open and operate a known web app
without hard-coding selectors into the agent loop. Unknown sites can be added
as another JSON file under web_adapters/.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
ADAPTER_DIR = ROOT / "web_adapters"


def _load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: object required")
    for key in ("id", "name", "match", "actions"):
        if not data.get(key):
            raise ValueError(f"{path.name}: missing {key}")
    return data


def list_adapters() -> list[dict]:
    manifest = json.loads((ADAPTER_DIR / "manifest.json").read_text(encoding="utf-8-sig"))
    out = []
    for name in manifest.get("adapters") or []:
        try:
            out.append(_load(ADAPTER_DIR / name))
        except Exception:
            continue
    return out


def get_adapter(adapter_id: str) -> dict | None:
    return next((a for a in list_adapters() if a.get("id") == adapter_id), None)


def match_adapter(url: str) -> dict | None:
    host = (urlparse(url).hostname or "").lower()
    for adapter in list_adapters():
        for pattern in adapter.get("match") or []:
            p = str(pattern).lower().lstrip("*.")
            if host == p or host.endswith("." + p) or (pattern.startswith("*.") and host.endswith(p)):
                return adapter
    return None
