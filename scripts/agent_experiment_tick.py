"""Run experiment verdicts once; safe for cron/CI.

No automatic promotion unless --approved-by is explicitly supplied.
"""
import argparse
import json
import sys

from core.services.agent_experiment_service import evaluate_all, promote
from core.services.edition import is_community


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", default="running")
    ap.add_argument("--approved-by", default="")
    args = ap.parse_args()
    if is_community():
        print(json.dumps({"ok": False, "error": "credits/experiments disabled in community"}))
        return 1
    rows = evaluate_all(status=args.status)
    promoted = []
    if args.approved_by:
        for row in rows:
            if row["verdict"]["decision"] == "promote_candidate":
                promoted.append({"experiment_id": row["experiment_id"],
                                 **promote(row["experiment_id"], args.approved_by)})
    print(json.dumps({"ok": True, "experiments": rows, "promoted": promoted}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
