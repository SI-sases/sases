"""Guarded failover watchdog. Dry-run by default; never auto-acquires without explicit env."""
import argparse
import os
import time
from datetime import datetime

import httpx

HZ = "http://127.0.0.1:8001"
PEER = "http://127.0.0.1:8001"


def hz_alive():
    try:
        return httpx.get(HZ + "/health", trust_env=False, timeout=3).status_code == 200
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--checks", type=int, default=3)
    args = ap.parse_args()
    results = []
    for _ in range(max(1, args.checks)):
        results.append(hz_alive())
        time.sleep(2)
    print(datetime.now().isoformat(), "hz_checks", results)
    if any(results):
        print("HZ healthy; no failover")
        return 0
    if not args.execute:
        print("HZ down; dry-run only; would acquire fence on peer")
        return 2
    if os.environ.get("SASES_FAILOVER_CONFIRM") != "YES":
        print("refusing: SASES_FAILOVER_CONFIRM != YES")
        return 3
    # Best-effort HZ write freeze via fence step-down before peer takeover.
    try:
        sd = httpx.post(HZ + "/hive/fence/step-down", trust_env=False, timeout=5)
        print("hz step-down", sd.status_code, sd.text[:120])
    except Exception as exc:
        print("hz step-down unavailable", exc)
    # Quorum guard: if the third node still sees an active HZ lease, do not split-brain.
    try:
        third = httpx.get("http://127.0.0.1:8001/hive/fence", trust_env=False, timeout=5).json()
        if third.get("active") and third.get("leader_id") == "hz-127.0.0.1":
            print("refusing: third node still sees active HZ lease", third.get("lease_until"))
            return 5
    except Exception as exc:
        print("refusing: third node quorum unavailable", exc)
        return 5
    r = httpx.post(PEER + "/hive/fence/acquire", json={"ttl_seconds": 300}, trust_env=False, timeout=10)
    print("acquire", r.status_code, r.text[:300])
    return 0 if r.status_code == 200 else 4


if __name__ == "__main__":
    raise SystemExit(main())
