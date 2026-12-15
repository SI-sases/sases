"""Optional host-to-IP fallback for unstable public DNS on a configured client."""
from __future__ import annotations

import json
import os
import socket
from pathlib import Path


def install_configured(root: str | Path | None = None) -> bool:
    root = Path(root or Path(__file__).resolve().parent.parent)
    path = root / "client_config.json"
    try:
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False
    raw = cfg.get("dns_fallbacks") or {}
    mapping = {str(k).strip(): str(v).strip() for k, v in raw.items() if str(k).strip() and str(v).strip()}
    if not mapping:
        return False
    original = socket.getaddrinfo

    def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        mapped = mapping.get(host)
        if mapped:
            return original(mapped, port, family, type, proto, flags)
        return original(host, port, family, type, proto, flags)

    socket.getaddrinfo = getaddrinfo
    return True
