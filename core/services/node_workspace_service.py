"""Local-first node workspace. User content stays on the user's machine."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

SAFE_ID = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")


def root() -> Path:
    configured = (os.environ.get("SASES_NODE_WORKSPACE") or "").strip()
    base = Path(configured) if configured else (Path("data") / "node_workspace")
    return base.resolve()


def user_dir(sases_id: str) -> Path:
    if not SAFE_ID.match(sases_id or ""):
        raise ValueError("invalid sases_id")
    p = root() / sases_id
    p.mkdir(parents=True, exist_ok=True)
    (p / "graphs").mkdir(exist_ok=True)
    (p / "assets").mkdir(exist_ok=True)
    return p


def info(sases_id: str) -> dict:
    p = user_dir(sases_id)
    graphs = sorted(x.stem for x in (p / "graphs").glob("*.json"))
    return {"sases_id": sases_id, "path": str(p), "graphs": graphs}


def save_graph(sases_id: str, graph_uid: str, graph: dict, name: str = "", version: int = 1) -> dict:
    if not SAFE_ID.match(graph_uid or ""):
        raise ValueError("invalid graph_uid")
    p = user_dir(sases_id)
    path = p / "graphs" / (graph_uid + ".json")
    payload = {"graph_uid": graph_uid, "owner": sases_id, "name": name, "version": int(version), "graph": graph}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    manifest = {"graph_uid": graph_uid, "owner": sases_id, "name": name, "version": int(version), "file": str(path.name)}
    (p / "manifest.json").write_text(json.dumps({"graphs": [manifest]}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"path": str(path), "manifest": str(p / "manifest.json")}
