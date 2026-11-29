"""Retention cleanup for generated SASES data."""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path


def cleanup(root: Path | None = None, days: dict[str, int] | None = None) -> dict:
    root = root or Path("data")
    days = days or {"verify": 7, "browser_snapshots": 3, "avatars": 30}
    removed = {}
    for name, ttl in days.items():
        folder = root / name
        if not folder.is_dir():
            continue
        cutoff = time.time() - ttl * 86400
        count = 0
        for item in folder.iterdir():
            try:
                if item.stat().st_mtime < cutoff:
                    if item.is_dir():
                        shutil.rmtree(item)
                    else:
                        item.unlink()
                    count += 1
            except Exception:
                continue
        removed[name] = count
    return removed
