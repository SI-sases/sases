"""Verify a portable client zip against deploy_contract.json (no extraction)."""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("zip_path")
    ap.add_argument("--contract", default=str(ROOT / "deploy_contract.json"))
    args = ap.parse_args()
    contract = json.loads(Path(args.contract).read_text(encoding="utf-8"))
    problems: list[str] = []
    with zipfile.ZipFile(args.zip_path) as z:
        names = set(z.namelist())
        for required in contract.get("required_files", []):
            if required not in names:
                problems.append("missing file: " + required)
        for rel, snippets in contract.get("required_snippets", {}).items():
            if rel not in names:
                continue
            text = z.read(rel).decode("utf-8", errors="ignore")
            for snippet in snippets:
                if snippet not in text:
                    problems.append(f"missing snippet in {rel}: {snippet}")
        for forbidden in contract.get("forbidden_files", []):
            for name in names:
                if name == forbidden or name.endswith("/" + forbidden):
                    problems.append("forbidden file: " + name)
        manifest = "data/static_manifest.json"
        if manifest in names:
            try:
                json.loads(z.read(manifest).decode("utf-8"))
            except Exception as exc:
                problems.append("static_manifest invalid: " + str(exc))
    result = {"ok": not problems, "zip": args.zip_path, "problems": problems}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
