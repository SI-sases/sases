#!/usr/bin/env python3
"""Build a SHA256-verified client hotfix (files scope).

This does not build a full installer. It only packages the changed files
that client_updater.apply_files() is allowed to replace.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import zipfile
from pathlib import Path

ALLOWED_ROOTS = ("core", "static", "scripts", "launcher", "wireguard", "harness_modules")


def _safe(rel: str) -> str:
    rel = rel.replace("\\", "/").lstrip("/")
    parts = [p for p in rel.split("/") if p and p not in (".", "..")]
    if not parts or parts[0] not in ALLOWED_ROOTS:
        raise SystemExit("path not allowed: " + rel)
    return "/".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--files", nargs="+", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--build", default="")
    parser.add_argument("--out-dir", default=r"D:\sases_build\hotfix")
    parser.add_argument("--base-url", default="/static/downloads")
    args = parser.parse_args()

    root = Path.cwd()
    files = sorted({_safe(f) for f in args.files})
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_name = "client_update_" + args.version.replace("/", "-") + ".zip"
    zip_path = out_dir / zip_name

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in files:
            src = root / rel
            if not src.is_file():
                raise SystemExit("missing file: " + rel)
            zf.write(src, rel)

    data = zip_path.read_bytes()
    manifest = {
        "version": args.version,
        "build": args.build,
        "channel": "test",
        "scope": "files",
        "files": files,
        "package_url": args.base_url.rstrip("/") + "/" + zip_name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
    }
    (out_dir / "client_version.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "zip": str(zip_path), "manifest": str(out_dir / "client_version.json"),
                      "files": files, "size": len(data), "sha256": manifest["sha256"]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
