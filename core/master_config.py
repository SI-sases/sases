"""Single source for the cloud master endpoint.

Order: explicit environment, client_config.json, local fallback only for a
node that is itself the Hive master. Other nodes must configure a master so an
empty value remains visible as a configuration error.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


def _config() -> dict:
    root = Path(__file__).resolve().parents[1]
    for name in ("client_config.json", "client_config.example.json"):
        path = root / name
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                return data
        except Exception:
            continue
    return {}


def master_url() -> str:
    for key in ("SASES_MASTER_URL", "HIVE_MASTER"):
        value = os.environ.get(key, "").strip().rstrip("/")
        if value:
            return value
    cfg = _config()
    for key in ("master_url", "hive_master", "cloud_url", "base_url"):
        value = str(cfg.get(key) or "").strip().rstrip("/")
        if value:
            return value
    if os.environ.get("HIVE_ROLE", "").strip().lower() == "master":
        port = os.environ.get("SASES_PORT", "8001").strip() or "8001"
        return f"http://127.0.0.1:{port}"
    return ""


def hive_peers() -> list[str]:
    raw = os.environ.get("SASES_HIVE_PEERS", "").strip()
    if raw:
        return [x.strip().rstrip("/") for x in raw.split(",") if x.strip()]
    cfg = _config()
    values = cfg.get("hive_peers")
    if isinstance(values, list):
        return [str(x).strip().rstrip("/") for x in values if str(x).strip()]
    master = master_url()
    return [master] if master else []
