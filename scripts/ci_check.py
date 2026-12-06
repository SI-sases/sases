"""Local/CI gate: tests, then optional artifact verification."""
from __future__ import annotations
import argparse, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", default="")
    ap.add_argument("--exe", default="")
    ap.add_argument("--window-title", default="")
    ap.add_argument("--skip-tests", action="store_true")
    args = ap.parse_args()
    if not args.skip_tests:
        rc = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "--ignore=tests/ui"], cwd=str(ROOT)).returncode
        if rc != 0:
            print("[ci] tests failed", file=sys.stderr)
            return rc
    if args.zip:
        cmd = [sys.executable, "scripts/engineering_check.py", "--goal", "ci artifact check",
               "--zip", args.zip]
        if args.exe: cmd += ["--exe", args.exe]
        if args.window_title: cmd += ["--window-title", args.window_title]
        rc = subprocess.run(cmd, cwd=str(ROOT)).returncode
        if rc != 0:
            print("[ci] artifact verification failed", file=sys.stderr)
            return rc
    print("[ci] ok")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
