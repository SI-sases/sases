"""Read-only Hive three-node eval. Never writes to production."""
import json
from datetime import datetime
from pathlib import Path
import httpx

NODES = {"hz": "http://127.0.0.1:8001", "peer": "http://127.0.0.1:8001", "third": "http://127.0.0.1:8001"}
REPORT = Path(r"D:\SASES-Tasks\evals\hive_report.json")


def get(base, path):
    r = httpx.get(base + path, trust_env=False, timeout=8)
    return r.status_code, (r.json() if "json" in r.headers.get("content-type", "") else r.text)


def main():
    out = {"at": datetime.now().isoformat(), "nodes": {}, "checks": {}, "warnings": []}
    for name, base in NODES.items():
        try:
            code, body = get(base, "/health")
            out["nodes"][name] = {"health": code, "node_id": body.get("node_id"), "version": body.get("version"),
                                  "schema": body.get("schema_version"), "protocol": body.get("credit_protocol")}
        except Exception as e:
            out["nodes"][name] = {"health": None, "error": str(e)}
    out["checks"]["all_health"] = all(v.get("health") == 200 for v in out["nodes"].values())
    out["checks"]["schema_24"] = all(v.get("schema") == 24 for v in out["nodes"].values())
    out["checks"]["protocol_match"] = len({v.get("protocol") for v in out["nodes"].values()}) == 1
    leaders = []
    summaries = {}
    for name, base in NODES.items():
        try:
            c, f = get(base, "/hive/fence")
            leaders.append(f.get("leader_id"))
        except Exception:
            leaders.append(None)
        try:
            c, s = get(base, "/hive/ledger/summary")
            summaries[name] = s
        except Exception:
            summaries[name] = None
    out["checks"]["single_leader"] = len(set(leaders)) == 1 and leaders[0] == "hz-127.0.0.1"
    out["checks"]["ledger_summary_present"] = all(v is not None for v in summaries.values())
    totals = {k: (v or {}).get("totals") for k, v in summaries.items()}
    out["checks"]["ledger_totals_match"] = len({json.dumps(v, sort_keys=True) for v in totals.values()}) == 1
    if not out["checks"]["ledger_totals_match"]:
        out["warnings"].append("ledger summary differs across nodes: " + json.dumps(totals, ensure_ascii=False))
    out["summaries"] = summaries
    out["leaders"] = leaders
    out["passed"] = all(out["checks"].values())
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
