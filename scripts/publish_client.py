"""Publish a client package only after the engineering release gate passes."""
from __future__ import annotations
import argparse, json, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.services import engineering_service as eng

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--dest", required=True, help="target directory, e.g. static/downloads")
    ap.add_argument("--manifest", default="")
    args = ap.parse_args()
    gate = eng.release_ready(args.zip)
    print(json.dumps(gate, ensure_ascii=False, indent=2))
    if not gate.get("ok"):
        print("[publish] refused by release gate", file=sys.stderr)
        return 1
    src = Path(args.zip)
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / src.name
    shutil.copy2(src, target)
    if args.manifest and Path(args.manifest).is_file():
        shutil.copy2(args.manifest, dest / Path(args.manifest).name)
    print(json.dumps({"ok": True, "published": str(target), "sha256": gate.get("zip_sha256")}, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
