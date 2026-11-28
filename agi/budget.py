"""Simple daily budget counters for continuous execution."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path


def _path() -> Path:
    return Path(os.environ.get("SASES_BUDGET_FILE", "data/budget.json"))


def _load() -> dict:
    path = _path()
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(data: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _day() -> str:
    return time.strftime("%Y-%m-%d")


def remaining(key: str, limit: int) -> int:
    data = _load()
    used = int((data.get(_day()) or {}).get(key) or 0)
    return max(0, limit - used)


def allow(key: str, limit_env: str) -> bool:
    raw = os.environ.get(limit_env, "").strip()
    if not raw:
        return True
    try:
        limit = int(raw)
    except ValueError:
        return True
    return limit <= 0 or remaining(key, limit) > 0


def spend(key: str) -> None:
    data = _load()
    day = _day()
    bucket = data.setdefault(day, {})
    bucket[key] = int(bucket.get(key) or 0) + 1
    _save(data)
