"""Independent verification for code-changing tasks.

The modifying agent never certifies its own work.  A baseline is captured
before the change and this module decides pass/rollback afterwards.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import sys
import subprocess
import time
from pathlib import Path


def _root() -> Path:
    return Path(os.environ.get("SASES_REPO_ROOT", ".")).resolve()


def _dir(task_id: int) -> Path:
    path = _root() / "data" / "verify" / str(task_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_verifications ("
        "task_id INTEGER PRIMARY KEY, status TEXT, manifest_json TEXT, "
        "result_json TEXT, created_at INTEGER, updated_at INTEGER)"
    )
    conn.commit()


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def begin(conn: sqlite3.Connection, task_id: int, files: list[str]) -> dict:
    ensure_schema(conn)
    root = _root()
    base = _dir(task_id) / "baseline"
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    manifest = {}
    for rel in files:
        src = (root / rel).resolve()
        if root not in src.parents and src != root:
            return {"ok": False, "error": "path outside repo", "file": rel}
        if not src.is_file():
            return {"ok": False, "error": "missing file", "file": rel}
        dst = base / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        manifest[rel] = _hash(src)
    now = int(time.time())
    conn.execute(
        "INSERT INTO agi_verifications(task_id,status,manifest_json,result_json,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?) ON CONFLICT(task_id) DO UPDATE SET status=excluded.status,"
        "manifest_json=excluded.manifest_json,result_json=excluded.result_json,updated_at=excluded.updated_at",
        (task_id, "verifying", json.dumps(manifest, ensure_ascii=False), "{}", now, now))
    conn.commit()
    return {"ok": True, "manifest": manifest}


def _secret_scan(diff: str) -> list[str]:
    bad = []
    for line in diff.splitlines():
        if line.startswith("+") and any(k in line for k in ("API_KEY=", "SECRET_KEY=", "password=", "sk-")):
            bad.append(line[:160])
    return bad


def verify(conn: sqlite3.Connection, task_id: int, tests: list[str] | None = None,
           health_url: str = "") -> dict:
    ensure_schema(conn)
    row = conn.execute("SELECT manifest_json FROM agi_verifications WHERE task_id=?", (task_id,)).fetchone()
    if not row:
        return {"ok": False, "error": "no baseline"}
    manifest = json.loads(row[0] or "{}")
    root = _root()
    checks = []
    changed = []

    for rel, old_hash in manifest.items():
        src = root / rel
        if not src.is_file():
            checks.append({"name": "exists", "file": rel, "ok": False})
            continue
        if _hash(src) != old_hash:
            changed.append(rel)

    for rel in changed:
        if rel.endswith(".py"):
            proc = subprocess.run([sys.executable, "-m", "py_compile", str(root / rel)],
                                  capture_output=True, text=True, timeout=60)
            checks.append({"name": "py_compile", "file": rel, "ok": proc.returncode == 0,
                           "stderr": proc.stderr[-1000:]})
        elif rel.endswith(".js"):
            proc = subprocess.run(["node", "--check", str(root / rel)],
                                  capture_output=True, text=True, timeout=60)
            checks.append({"name": "node_check", "file": rel, "ok": proc.returncode == 0,
                           "stderr": proc.stderr[-1000:]})

    try:
        diff = subprocess.run(["git", "diff", "--", *manifest.keys()], cwd=root,
                              capture_output=True, text=True, timeout=60).stdout
        bad = _secret_scan(diff)
        checks.append({"name": "diff_secret_scan", "ok": not bad, "findings": bad})
    except Exception as exc:
        checks.append({"name": "diff_secret_scan", "ok": False, "error": str(exc)})

    if tests:
        tool = subprocess.run([sys.executable, "-m", "pytest", "--version"],
                              capture_output=True, text=True, timeout=20)
        if tool.returncode != 0:
            checks.append({"name": "pytest_toolchain", "ok": False,
                           "error": (tool.stderr or tool.stdout)[-500:]})
            _restore(task_id, manifest)
            result = {"ok": False, "status": "blocked", "changed": changed, "checks": checks}
            conn.execute("UPDATE agi_verifications SET status='blocked',result_json=?,updated_at=? WHERE task_id=?",
                         (json.dumps(result, ensure_ascii=False), int(time.time()), task_id))
            conn.commit()
            return result
        proc = subprocess.run([sys.executable, "-m", "pytest", *tests, "-q"], cwd=root,
                              capture_output=True, text=True, timeout=300)
        checks.append({"name": "pytest", "ok": proc.returncode == 0,
                       "tail": (proc.stdout or proc.stderr)[-2000:]})

    if health_url:
        try:
            import urllib.request
            with urllib.request.urlopen(health_url, timeout=10) as resp:
                payload = json.loads(resp.read().decode("utf-8", "replace"))
            checks.append({"name": "health", "ok": bool(payload.get("ok")),
                           "url": health_url})
        except Exception as exc:
            checks.append({"name": "health", "ok": False, "error": str(exc)})
    ok = all(c.get("ok") for c in checks)
    if not ok:
        _restore(task_id, manifest)
    status = "verified" if ok else "rolled_back"
    now = int(time.time())
    result = {"ok": ok, "status": status, "changed": changed, "checks": checks}
    conn.execute("UPDATE agi_verifications SET status=?,result_json=?,updated_at=? WHERE task_id=?",
                 (status, json.dumps(result, ensure_ascii=False), now, task_id))
    conn.commit()
    return result


def _restore(task_id: int, manifest: dict) -> None:
    root = _root()
    base = _dir(task_id) / "baseline"
    for rel in manifest:
        src = base / rel
        if src.is_file():
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
