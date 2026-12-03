"""Build a portable package, then require engineering evidence before success."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(cmd):
    print("+", " ".join(str(x) for x in cmd), flush=True)
    return subprocess.run(cmd, cwd=str(ROOT)).returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--goal", default="build and verify portable package")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stage", required=True)
    ap.add_argument("--python-embed", default=r"D:\sases_build\portable_stage_clean\python-embed")
    ap.add_argument("--exe", default=str(ROOT / "launcher" / "dist" / "SASES启动器.exe"))
    ap.add_argument("--health-url", default="")
    ap.add_argument("--window-title", default="")
    ap.add_argument("--skip-build", action="store_true")
    args = ap.parse_args()

    if not args.skip_build:
        rc = run([sys.executable, "scripts/build_portable.py", "--root", str(ROOT),
                  "--out", args.out, "--stage", args.stage,
                  "--python-embed", args.python_embed])
        if rc != 0:
            print("[build-and-verify] build failed", file=sys.stderr)
            return rc

    cmd = [sys.executable, "scripts/engineering_check.py", "--goal", args.goal,
           "--zip", args.out, "--exe", args.exe]
    if args.health_url:
        cmd += ["--health-url", args.health_url]
    if args.window_title:
        cmd += ["--window-title", args.window_title]
    rc = run(cmd)
    if rc != 0:
        print("[build-and-verify] verification failed; do not publish", file=sys.stderr)
        return rc
    print("[build-and-verify] verified; publish is allowed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
