"""Run an engineering task with evidence and independent verification."""
from __future__ import annotations

import argparse
import hashlib
import time
import json
import os
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.services import engineering_service as eng
from core.services import check_registry


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _health(url: str) -> tuple[bool, str]:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8") or "{}")
        return bool(data.get("ok")), json.dumps(data, ensure_ascii=False)[:1000]
    except Exception as exc:
        return False, str(exc)


def _window(title: str, timeout: int = 60) -> tuple[bool, str]:
    if os.name != "nt":
        return False, "not windows"
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    deadline = time.time() + max(1, int(timeout))
    found = []
    while time.time() < deadline:
        found = []

        def cb(hwnd, _):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if title.lower() in buf.value.lower() and user32.IsWindowVisible(hwnd):
                    found.append(buf.value)
            return True

        user32.EnumWindows(CB(cb), 0)
        if found:
            return True, json.dumps(found, ensure_ascii=False)
        time.sleep(1)
    return False, json.dumps(found, ensure_ascii=False)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--goal", required=True)
    ap.add_argument("--target", default="desktop")
    ap.add_argument("--build-command", default="")
    ap.add_argument("--zip", default="")
    ap.add_argument("--exe", default="")
    ap.add_argument("--manifest", default="")
    ap.add_argument("--health-url", default="")
    ap.add_argument("--window-title", default="")
    ap.add_argument("--window-timeout", type=int, default=60)
    ap.add_argument("--max-attempts", type=int, default=2)
    ap.add_argument("--rollback-command", default="")
    ap.add_argument("--check", action="append", default=[], help="generic check: file:/sha256:/http:/window:/command:")
    args = ap.parse_args()

    if args.zip:
        os.environ["SASES_DISK_PATH"] = str(Path(args.zip).resolve().parent)
    caps = eng.capabilities()
    run_id = eng.create_run(args.goal, args.target, {"checks": vars(args)}, args.max_attempts)
    eng.add_step(run_id, "capabilities", "passed" if caps.get("ok") else "failed",
                 evidence=caps)
    if not caps.get("ok"):
        eng.finish(run_id, "blocked", "env_missing", "capabilities not ok")
        print(json.dumps({"run_id": run_id, "status": "blocked", "failure_type": "env_missing",
                          "capabilities": caps}, ensure_ascii=False, indent=2))
        return 2

    for spec in args.check:
        result = check_registry.run(spec)
        eng.add_evidence(run_id, "check:" + str(result.get("kind")), str(result.get("target") or ""),
                         "", result)
        eng.add_step(run_id, "check:" + str(result.get("kind")), "passed" if result.get("ok") else "failed",
                     evidence=result)
        if not result.get("ok"):
            ftype = eng.classify_failure(str(result.get("kind")), str(result.get("detail")))
            eng.finish(run_id, "failed", ftype, json.dumps(result, ensure_ascii=False))
            print(json.dumps({"run_id": run_id, "status": "failed", "failure_type": ftype,
                              "check": result}, ensure_ascii=False, indent=2))
            return 1

    if args.build_command:
        proc = None
        for attempt in range(1, max(1, args.max_attempts) + 1):
            proc = subprocess.run(args.build_command, shell=True, cwd=str(ROOT),
                                  capture_output=True, text=True)
            eng.add_step(run_id, f"build_attempt_{attempt}", "passed" if proc.returncode == 0 else "failed",
                         command=args.build_command, exit_code=proc.returncode,
                         evidence={"stdout": proc.stdout[-2000:], "stderr": proc.stderr[-2000:]})
            if proc.returncode == 0:
                break
            if attempt < args.max_attempts:
                time.sleep(2)
        if proc is not None and proc.returncode != 0:
            if args.rollback_command:
                rb = subprocess.run(args.rollback_command, shell=True, cwd=str(ROOT), capture_output=True, text=True)
                eng.add_step(run_id, "rollback", "passed" if rb.returncode == 0 else "failed",
                             command=args.rollback_command, exit_code=rb.returncode,
                             evidence={"stdout": rb.stdout[-1000:], "stderr": rb.stderr[-1000:]})
                eng.finish(run_id, "rolled_back", "build_failed", (proc.stderr or proc.stdout)[-1000:])
                print(json.dumps({"run_id": run_id, "status": "rolled_back"}, ensure_ascii=False, indent=2))
                return 1
            ftype = eng.classify_failure("build", proc.stderr or proc.stdout)
            eng.finish(run_id, "failed", ftype, (proc.stderr or proc.stdout)[-1000:])
            print(json.dumps({"run_id": run_id, "status": "failed", "failure_type": ftype}, ensure_ascii=False, indent=2))
            return 1

    if args.zip:
        zpath = Path(args.zip)
        ok = zpath.is_file()
        detail = {}
        if ok:
            with zipfile.ZipFile(zpath) as zf:
                names = set(zf.namelist())
                detail["has_python"] = "python-embed/python.exe" in names
                detail["has_exe"] = "SASES启动器.exe" in names
                if args.exe and Path(args.exe).is_file():
                    built = _sha(Path(args.exe))
                    packaged = hashlib.sha256(zf.read("SASES启动器.exe")).hexdigest() if detail["has_exe"] else ""
                    detail["exe_match"] = built == packaged
                    detail["built_exe_sha256"] = built
                    detail["packaged_exe_sha256"] = packaged
                    ok = ok and detail["exe_match"]
        eng.add_evidence(run_id, "package", str(zpath), _sha(zpath) if zpath.is_file() else "", detail)
        eng.add_step(run_id, "artifact_verify", "passed" if ok else "failed", evidence=detail)
        if not ok:
            ftype = "artifact_mismatch" if detail.get("exe_match") is False else "build_failed"
            eng.finish(run_id, "failed", ftype, json.dumps(detail, ensure_ascii=False))
            print(json.dumps({"run_id": run_id, "status": "failed", "failure_type": ftype,
                              "detail": detail}, ensure_ascii=False, indent=2))
            return 1

    if args.health_url:
        ok, detail = _health(args.health_url)
        eng.add_evidence(run_id, "health", args.health_url, "", {"detail": detail})
        eng.add_step(run_id, "runtime_probe", "passed" if ok else "failed", evidence={"detail": detail})
        if not ok:
            eng.finish(run_id, "failed", "runtime_unhealthy", detail)
            print(json.dumps({"run_id": run_id, "status": "failed", "failure_type": "runtime_unhealthy"}, ensure_ascii=False, indent=2))
            return 1

    if args.window_title:
        ok, detail = _window(args.window_title, args.window_timeout)
        eng.add_evidence(run_id, "window", "", "", {"title": args.window_title, "detail": detail})
        eng.add_step(run_id, "ui_probe", "passed" if ok else "failed", evidence={"detail": detail})
        if not ok:
            eng.finish(run_id, "failed", "ui_missing", detail)
            print(json.dumps({"run_id": run_id, "status": "failed", "failure_type": "ui_missing"}, ensure_ascii=False, indent=2))
            return 1

    result = eng.finish(run_id, "succeeded")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
