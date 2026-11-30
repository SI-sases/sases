"""Archive stale project knowledge chunks (dry-run by default)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.services import project_service


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=180)
    parser.add_argument("--freshness", type=float, default=0.4)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--user-id", type=int, default=None)
    args = parser.parse_args()
    result = project_service.archive_stale_documents(
        days=args.days, freshness_max=args.freshness,
        dry_run=not args.apply, user_id=args.user_id)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
