"""Discover external instruments without loading or executing them."""
from __future__ import annotations

import os
from pathlib import Path

SCAN_PATHS = [
    Path(r"C:/Program Files/Common Files/VST3"),
    Path(r"D:/yinyuan/kang tai ke"),
]


def scan(limit: int = 200) -> list[dict]:
    found = []
    seen = set()
    for base in SCAN_PATHS:
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if len(found) >= limit:
                break
            if not path.is_file():
                continue
            if path.suffix.lower() not in (".vst3", ".dll"):
                continue
            key = str(path).lower()
            if key in seen:
                continue
            seen.add(key)
            found.append({"name": path.stem, "path": str(path),
                          "kind": "vst3" if path.suffix.lower() == ".vst3" else "vst2",
                          "runtime": "external", "available": True})
    return sorted(found, key=lambda x: x["name"].lower())


def resolve(config: dict) -> dict:
    config = config or {}
    path = str(config.get("path") or "").strip()
    if not path:
        return {"status": "unbound", "runtime": "external", "error": "instrument path not configured"}
    p = Path(path)
    if not p.exists():
        return {"status": "unbound", "runtime": "external", "path": path, "error": "instrument path not found"}
    return {"status": "unbound", "runtime": "external", "path": path,
            "name": str(config.get("name") or p.stem),
            "error": "VST hosting is not enabled; export MIDI and render in Cubase"}
