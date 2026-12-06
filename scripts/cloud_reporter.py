"""Report a cloud node health problem to the Shenzhen AGI outbox."""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

LOCAL = os.environ.get("SASES_LOCAL_URL", "http://127.0.0.1:8001").rstrip("/")
AGI = os.environ.get("SASES_AGI_URL", "http://127.0.0.1:8099").rstrip("/")
TOKEN = os.environ.get("SASES_AGI_TOKEN", "")
if not TOKEN:
    try:
        TOKEN = Path(os.environ.get("SASES_AGI_TOKEN_FILE", "data/agi.fleet.token")).read_text(
            encoding="utf-8").strip()
    except Exception:
        TOKEN = ""


def _get(url: str) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8") or "{}")


def main() -> int:
    try:
        health = _get(LOCAL + "/health")
    except Exception as exc:
        health = {"ok": False, "error": str(exc)}
    node = str(health.get("node_id") or os.environ.get("SASES_NODE_ID") or "unknown")
    if health.get("ok"):
        body = json.dumps({"node_id": node, "version": health.get("version") or "",
                           "health": "ok"}, ensure_ascii=False).encode()
        req = urllib.request.Request(AGI + "/nodes/heartbeat", data=body, method="POST",
                                     headers={"Content-Type": "application/json",
                                              "X-SASES-AGI-Token": TOKEN})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=10) as resp:
            print(resp.read().decode("utf-8"))
        return 0
    node = str(health.get("node_id") or os.environ.get("SASES_NODE_ID") or "unknown")
    message = f"云端节点 {node} 健康异常: {health.get('error') or health}"
    body = json.dumps({"node_id": node, "message": message, "severity": "critical",
                       "correlation_id": f"node:{node}:health"}, ensure_ascii=False).encode()
    req = urllib.request.Request(AGI + "/feedback/report", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "X-SASES-AGI-Token": TOKEN})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=10) as resp:
        print(resp.read().decode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
