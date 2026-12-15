"""Client for the optional central Wisdom directory service.

The directory stores only signed manifests. User graph content and local data
stay on the publishing node. Configure with client_config.json or environment:
  wisdom_hub_url, wisdom_token
  SASES_WISDOM_HUB_URL, SASES_WISDOM_TOKEN
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx


def _config() -> dict:
    root = Path(__file__).resolve().parents[1]
    for name in ("client_config.json", "client_config.example.json"):
        path = root / name
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                return data
        except Exception:
            continue
    return {}


def _value(env_name: str, key: str) -> str:
    return str(os.environ.get(env_name, "") or _config().get(key, "") or "").strip()


def hub_url() -> str:
    return _value("SASES_WISDOM_HUB_URL", "wisdom_hub_url").rstrip("/")


def token() -> str:
    return _value("SASES_WISDOM_TOKEN", "wisdom_token")


def _post(path: str, payload: dict) -> bool:
    base = hub_url()
    if not base:
        return False
    headers = {"Content-Type": "application/json"}
    if token():
        headers["X-SASES-Wisdom-Token"] = token()
    try:
        response = httpx.post(base + path, json=payload, headers=headers, timeout=15, trust_env=False)
        if response.status_code >= 400:
            print(f"[wisdom-directory] {path} HTTP {response.status_code}")
            return False
        return True
    except Exception as exc:
        print(f"[wisdom-directory] {path} {type(exc).__name__}")
        return False


def publish_manifest(manifest: dict) -> bool:
    return _post("/directory/manifest", {"manifest": manifest})


def unpublish(node_uid: str) -> bool:
    return _post("/directory/unpublish", {"node_uid": node_uid})


def heartbeat(node_id: str) -> bool:
    if not node_id:
        return False
    return _post("/node/heartbeat", {"node_id": node_id})


def invoke(node_uid: str, caller_sases_id: str, params: dict | None = None) -> dict | None:
    base = hub_url()
    if not base:
        return None
    headers = {"Content-Type": "application/json", "X-SASES-Wisdom-Token": token()}
    try:
        response = httpx.post(base + "/invoke", json={"node_uid": node_uid, "caller_sases_id": caller_sases_id,
                                                     "params": params or {}}, headers=headers, timeout=15, trust_env=False)
        return response.json() if response.status_code == 200 else None
    except Exception:
        return None


def get_invocation(invocation_id: str) -> dict | None:
    base = hub_url()
    if not base or not invocation_id:
        return None
    headers = {"X-SASES-Wisdom-Token": token()}
    try:
        response = httpx.get(base + "/invoke/" + invocation_id, headers=headers, timeout=15, trust_env=False)
        return response.json() if response.status_code == 200 else None
    except Exception:
        return None


def poll_invocations(owner_sases_id: str) -> list[dict]:
    base = hub_url()
    if not base:
        return []
    headers = {"Content-Type": "application/json", "X-SASES-Wisdom-Token": token()}
    try:
        response = httpx.post(base + "/node/poll", json={"owner_sases_id": owner_sases_id},
                              headers=headers, timeout=15, trust_env=False)
        if response.status_code != 200:
            return []
        return list(response.json().get("invocations") or [])
    except Exception:
        return []


def report_result(invocation_id: str, result=None, error: str = "") -> bool:
    base = hub_url()
    if not base:
        return False
    headers = {"Content-Type": "application/json", "X-SASES-Wisdom-Token": token()}
    try:
        response = httpx.post(base + "/node/result", json={"id": invocation_id, "result": result, "error": error},
                              headers=headers, timeout=15, trust_env=False)
        return response.status_code == 200
    except Exception:
        return False


def fetch_directory(limit: int = 50) -> list[dict]:
    base = hub_url()
    if not base:
        return []
    try:
        response = httpx.get(base + "/directory", params={"limit": int(limit)}, timeout=20, trust_env=False)
        if response.status_code != 200:
            print(f"[wisdom-directory] directory HTTP {response.status_code}")
            return []
        data = response.json()
        return data.get("items") if isinstance(data, dict) else []
    except Exception as exc:
        print(f"[wisdom-directory] directory {type(exc).__name__}")
        return []
