"""Write a deterministic manifest for deployed static assets."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path("static")


def main() -> int:
    files = {}
    for path in sorted(ROOT.rglob("*")):
        if path.is_file():
            rel = str(path.relative_to(ROOT)).replace("\\", "/")
            files[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    out = Path("data/static_manifest.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"files": files}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out} ({len(files)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
