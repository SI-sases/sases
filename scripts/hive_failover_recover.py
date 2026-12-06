"""Auto-return leadership to HZ after peer failover, guarded."""
import argparse
import os
import time

import httpx

HZ = "http://127.0.0.1:8001"
PEER = "http://127.0.0.1:8001"


def get(url):
    return httpx.get(url, trust_env=False, timeout=5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--execute", action="store_true")
    args = ap.parse_args()
    try:
        fence = get(PEER + "/hive/fence").json()
    except Exception as exc:
        print("peer fence unavailable", exc)
        return 1
    if fence.get("leader_id") != "peer-127.0.0.1":
        print("peer is not leader; no recovery needed")
        return 0
    checks = []
    for _ in range(3):
        try:
            checks.append(get(HZ + "/health").status_code == 200)
        except Exception:
            checks.append(False)
        time.sleep(3)
    print("hz_checks", checks)
    if not all(checks):
        print("HZ not healthy; keep peer leadership")
        return 0
    if not args.execute:
        print("HZ healthy and peer leader; dry-run would return leadership")
        return 2
    if os.environ.get("SASES_FAILOVER_CONFIRM") != "YES":
        print("refusing: SASES_FAILOVER_CONFIRM != YES")
        return 3
    r = httpx.post(PEER + "/hive/fence/step-down", trust_env=False, timeout=10)
    print("peer step-down", r.status_code, r.text[:160])
    r = httpx.post(HZ + "/hive/fence/acquire", json={"ttl_seconds": 300}, trust_env=False, timeout=10)
    print("hz acquire", r.status_code, r.text[:160])
    return 0 if r.status_code == 200 else 4


if __name__ == "__main__":
    raise SystemExit(main())
