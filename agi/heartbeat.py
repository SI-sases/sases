"""File heartbeats for service health visibility."""
from __future__ import annotations

import os
import time
from pathlib import Path


def _path(name: str) -> Path:
    return Path(os.environ.get("SASES_HEARTBEAT_DIR", "data")) / f"{name}.heartbeat"


def touch(name: str) -> None:
    path = _path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(int(time.time())), encoding="utf-8")


def age(name: str) -> float | None:
    try:
        return max(0.0, time.time() - float(_path(name).read_text(encoding="utf-8").strip()))
    except Exception:
        return None
