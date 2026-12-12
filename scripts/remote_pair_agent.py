"""B-side pairing agent: poll the controller once, write identity/config, start ops."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("SASES_ROOT") or Path(__file__).resolve().parents[1])
BASE_URL = (os.environ.get("SASES_MASTER_URL") or "http://127.0.0.1:8001").rstrip("/")
POLL_TOKEN = os.environ.get("SASES_PAIR_TOKEN", "").strip()
NODE_ID = os.environ.get("SASES_NODE_ID", "B").strip() or "B"


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def main() -> int:
    if not POLL_TOKEN:
        print(json.dumps({"ok": False, "error": "SASES_PAIR_TOKEN required"}))
        return 2
    req = urllib.request.Request(
        BASE_URL + "/remote/poll",
        headers={"X-SASES-Pair-Token": POLL_TOKEN},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode())
    if data.get("status") != "active" or not data.get("manifest"):
        print(json.dumps({"ok": False, "status": data.get("status")}))
        return 1

    identity_path = ROOT / "node_identity.json"
    identity = _read(identity_path)
    identity.update({
        "node_id": data.get("node_id") or identity.get("node_id") or NODE_ID,
        "manifest": data["manifest"],
    })
    _write(identity_path, identity)

    config_path = ROOT / "client_config.json"
    config = _read(config_path)
    config.update({
        "remote_enabled": True,
        "node_id": identity["node_id"],
        "master_url": BASE_URL,
        "hive_peers": [BASE_URL],
        "node_token": data.get("node_token", ""),
    })
    _write(config_path, config)

    env = os.environ.copy()
    env["SASES_BASE_URL"] = BASE_URL
    env["SASES_NODE_ID"] = identity["node_id"]
    script = ROOT / "scripts" / "client_ops_agent.py"
    started = False
    if script.exists():
        subprocess.Popen([sys.executable, str(script)], cwd=str(ROOT), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        started = True
    print(json.dumps({
        "ok": True,
        "node_id": identity["node_id"],
        "manifest_len": len(data["manifest"]),
        "ops_started": started,
        "root": str(ROOT),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
