"""List/verify a desktop target before any GUI action. Read-only by default."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.services import desktop_target_guard as guard


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--title", default="")
    ap.add_argument("--hwnd", type=int, default=0)
    ap.add_argument("--node-id", default="")
    ap.add_argument("--role", default="remote")
    ap.add_argument("--nonce", default="")
    ap.add_argument("--user-id", type=int, default=None)
    ap.add_argument("--screenshot", default="D:/SASES-Tasks/target_guard.png")
    args = ap.parse_args()

    if args.list:
        print(json.dumps([w.as_dict() for w in guard.list_windows(args.title)], ensure_ascii=False, indent=2))
        return 0
    if not args.hwnd or not args.node_id:
        ap.error("--hwnd and --node-id are required unless --list")
    print(json.dumps(guard.assert_target(args.hwnd, args.node_id, args.nonce,
                                         args.screenshot, args.role, args.user_id),
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
