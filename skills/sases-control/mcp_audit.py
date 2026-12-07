"""Append-only audit for MCP calls. Arguments are hashed, never stored raw."""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path


def _path() -> Path:
    return Path(os.environ.get("SASES_MCP_AUDIT_PATH", "data/mcp_audit.jsonl"))


def record(transport: str, method: str, tool: str = "", arguments: dict | None = None,
           ok: bool = True, error: str = "", duration_ms: int = 0) -> None:
    raw = json.dumps(arguments or {}, ensure_ascii=False, sort_keys=True)
    entry = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "transport": transport,
        "method": method,
        "tool": tool,
        "arguments_keys": sorted((arguments or {}).keys()),
        "arguments_hash": hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16],
        "ok": bool(ok),
        "error": str(error)[:300],
        "duration_ms": int(duration_ms),
    }
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
