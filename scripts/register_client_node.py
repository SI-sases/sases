"""Register this client with its SASES control node and write node_identity.json."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import httpx

_client = httpx.Client(trust_env=False, timeout=20)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from launcher.node_identity_store import load_or_create, _write, IDENTITY_FILE


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--node-id", required=True)
    ap.add_argument("--profile", default="edge")
    ap.add_argument("--base-url", default=os.environ.get("SASES_BASE_URL", "http://127.0.0.1:8001"))
    ap.add_argument("--username", default=os.environ.get("SASES_USERNAME", ""))
    ap.add_argument("--password", default=os.environ.get("SASES_PASSWORD", ""))
    args = ap.parse_args()
    if not args.username or not args.password:
        ap.error("--username/--password or SASES_USERNAME/SASES_PASSWORD required")
    base = args.base_url.rstrip("/")
    identity = load_or_create(str(ROOT))
    pub = identity.get("ed25519_public_key", "")
    login = _client.post(base + "/auth/login", json={"username": args.username, "password": args.password}, timeout=15)
    login.raise_for_status()
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    reg = _client.post(base + "/node/register", headers=headers, json={
        "node_id": args.node_id, "profile": args.profile, "ed25519_pubkey": pub,
        "credit_protocol": "sases-credit-v1",
    }, timeout=15)
    if reg.status_code == 409:
        print("register:", reg.text[:300])
    else:
        reg.raise_for_status()
    man = _client.get(base + "/node/manifest", headers=headers, params={"node_id": args.node_id}, timeout=15)
    man.raise_for_status()
    data = man.json()
    identity.update({
        "node_id": args.node_id,
        "profile": args.profile,
        "manifest": data["manifest"],
        "issuer_public_key": data.get("issuer_public_key", ""),
    })
    _write(str(ROOT / IDENTITY_FILE), identity)
    print(json.dumps({"ok": True, "node_id": args.node_id, "profile": args.profile,
                      "identity": str(ROOT / IDENTITY_FILE)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
