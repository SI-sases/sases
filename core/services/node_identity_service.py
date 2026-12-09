"""Persistent, automatic node identity for a SASES installation.

The user must never need to edit .env or client_config.json to get a node id.
Order:
  1. data/node_identity.json (authoritative)
  2. explicit SASES_NODE_ID (compatibility)
  3. client_config.json node_id (compatibility)
  4. generated node_<12 hex>
"""
from __future__ import annotations

import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path


def _identity_path(root: str | Path) -> Path:
    return Path(root) / "data" / "node_identity.json"


def _legacy_id(root: str | Path) -> str:
    value = (os.environ.get("SASES_NODE_ID") or "").strip()
    if value and value.lower() not in ("unknown", "node-a", "node-001"):
        return value
    try:
        cfg = json.loads((Path(root) / "client_config.json").read_text(encoding="utf-8-sig"))
        value = str(cfg.get("node_id") or "").strip()
        if value and value.lower() not in ("unknown", "node-a", "node-001"):
            return value
    except Exception:
        pass
    return ""


def ensure_identity(root: str | Path) -> dict:
    """Return the stable node identity, creating it atomically if needed."""
    root = Path(root)
    path = _identity_path(root)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict) and data.get("node_id"):
            return data
    except Exception:
        pass

    node_id = _legacy_id(root) or ("node_" + secrets.token_hex(6))
    data = {
        "node_id": node_id,
        "display_name": os.environ.get("COMPUTERNAME") or "我的电脑",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    os.makedirs(path.parent, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return data


def ensure_client_config(root: str | Path) -> dict:
    """Create a per-install client_config.json from the shipped example.

    The package must never contain a real client_config.json; this is generated
    once, with the stable node identity and local-only defaults.
    """
    root = Path(root)
    path = root / "client_config.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    data = {}
    try:
        data = json.loads((root / "client_config.example.json").read_text(encoding="utf-8-sig"))
    except Exception:
        data = {}
    ident = ensure_identity(root)
    data["node_id"] = ident["node_id"]
    data.setdefault("role", "local")
    data.setdefault("remote_enabled", False)
    data.setdefault("auto_update", True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data
