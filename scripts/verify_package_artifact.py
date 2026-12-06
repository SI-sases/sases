"""Independent artifact verifier: package EXE must match the built EXE."""
from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("zip_path")
    ap.add_argument("--exe", default=r"launcher\dist\SASES启动器.exe")
    ap.add_argument("--manifest", default="client_version.json")
    args = ap.parse_args()
    zpath = Path(args.zip_path)
    epath = Path(args.exe)
    problems = []
    if not zpath.is_file():
        problems.append("zip missing: " + str(zpath))
    if not epath.is_file():
        problems.append("exe missing: " + str(epath))
    zip_exe = None
    if zpath.is_file():
        with zipfile.ZipFile(zpath) as zf:
            names = zf.namelist()
            if "SASES启动器.exe" not in names:
                problems.append("package missing SASES启动器.exe")
            else:
                zip_exe = zf.read("SASES启动器.exe")
    expected = sha256_file(epath) if epath.is_file() else ""
    actual = hashlib.sha256(zip_exe).hexdigest() if zip_exe else ""
    if zip_exe is not None and expected and actual != expected:
        problems.append("package EXE hash mismatch: package=" + actual + " built=" + expected)
    manifest = {}
    mpath = Path(args.manifest)
    if mpath.is_file():
        try:
            manifest = json.loads(mpath.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append("manifest invalid: " + str(exc))
    result = {
        "ok": not problems,
        "zip": str(zpath),
        "zip_exe_size": len(zip_exe) if zip_exe else 0,
        "zip_exe_sha256": actual,
        "built_exe_sha256": expected,
        "manifest_build": manifest.get("build", ""),
        "problems": problems,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
