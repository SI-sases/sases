"""Read-only failover readiness check. Never acquires fence or stops nodes."""
import json
import time
from pathlib import Path
import httpx

NODES = {"hz": "http://127.0.0.1:8001", "peer": "http://127.0.0.1:8001", "third": "http://127.0.0.1:8001"}


def main():
    out = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "nodes": {}, "checks": {}, "warnings": []}
    for name, base in NODES.items():
        try:
            r = httpx.get(base + "/health", trust_env=False, timeout=5)
            out["nodes"][name] = {"health": r.status_code, **(r.json() if r.status_code == 200 else {})}
        except Exception as e:
            out["nodes"][name] = {"health": None, "error": str(e)}
    out["checks"]["all_health"] = all(v.get("health") == 200 for v in out["nodes"].values())
    try:
        f = httpx.get(NODES["hz"] + "/hive/fence", trust_env=False, timeout=5).json()
        out["fence"] = f
    except Exception as e:
        out["checks"]["fence"] = False
        out["warnings"].append("fence unavailable: " + str(e))
    else:
        out["checks"]["leader_hz"] = f.get("leader_id") == "hz-127.0.0.1"
        out["checks"]["lease_active"] = bool(f.get("active"))
    try:
        s = httpx.get(NODES["peer"] + "/hive/sync/health", trust_env=False, timeout=5).json()
        out["peer_sync"] = s
        out["checks"]["peer_sync_ok"] = bool((s.get("sync") or {}).get("last_sync_ok"))
    except Exception as e:
        out["checks"]["peer_sync_ok"] = False
        out["warnings"].append("peer sync health unavailable: " + str(e))
    standby = Path(r"D:\SASES-Tasks\hz-standby\users.db")
    out["standby"] = {"exists": standby.exists(), "size": standby.stat().st_size if standby.exists() else 0}
    out["checks"]["standby_exists"] = out["standby"]["exists"]
    out["ready_for_promote_drill"] = all(v for k, v in out["checks"].items() if k in ("all_health", "leader_hz", "peer_sync_ok", "standby_exists"))
    out["note"] = "This is read-only. Promotion requires maintenance window, HZ write freeze and fence step-down/acquire."
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ready_for_promote_drill"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
