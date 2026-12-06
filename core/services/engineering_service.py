"""Engineering run state, evidence, failure classification and release gates."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
import sys
import time
import uuid
from core.db import db_cursor

TERMINAL = {"succeeded", "failed", "blocked", "rolled_back"}
FAILURE_TYPES = {
    "env_missing", "build_failed", "artifact_mismatch", "runtime_unhealthy",
    "ui_missing", "test_failed", "permission_denied", "timeout", "io_error", "unknown",
}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS engineering_runs (
            id TEXT PRIMARY KEY, goal TEXT NOT NULL, target TEXT,
            status TEXT NOT NULL, stage TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 2,
            contract_json TEXT, evidence_json TEXT,
            failure_type TEXT, failure_reason TEXT,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL, finished_at TEXT
        )""")
        cur.execute("""CREATE TABLE IF NOT EXISTS engineering_steps (
            id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, seq INTEGER NOT NULL,
            name TEXT NOT NULL, status TEXT NOT NULL, command TEXT, exit_code INTEGER,
            stdout_path TEXT, stderr_path TEXT, evidence_json TEXT, created_at TEXT NOT NULL
        )""")
        cur.execute("""CREATE TABLE IF NOT EXISTS engineering_evidence (
            id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, kind TEXT NOT NULL,
            path TEXT, sha256 TEXT, meta_json TEXT, created_at TEXT NOT NULL
        )""")


def create_run(goal: str, target: str = "desktop", contract: dict | None = None,
               max_attempts: int = 2) -> str:
    ensure_schema()
    rid = "eng_" + uuid.uuid4().hex[:16]
    now = _now()
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO engineering_runs(id,goal,target,status,stage,attempts,max_attempts,contract_json,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (rid, str(goal), str(target), "planned", "preflight", 0, int(max_attempts), json.dumps(contract or {}, ensure_ascii=False), now, now))
    return rid


def add_step(run_id: str, name: str, status: str = "running", command: str = "",
             exit_code: int | None = None, stdout_path: str = "", stderr_path: str = "",
             evidence: dict | None = None) -> int:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT COALESCE(MAX(seq),0)+1 FROM engineering_steps WHERE run_id=?", (run_id,))
        seq = int(cur.fetchone()[0])
        cur.execute("INSERT INTO engineering_steps(run_id,seq,name,status,command,exit_code,stdout_path,stderr_path,evidence_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (run_id, seq, str(name), str(status), str(command), exit_code, str(stdout_path), str(stderr_path), json.dumps(evidence or {}, ensure_ascii=False), _now()))
        cur.execute("UPDATE engineering_runs SET stage=?, status='running', updated_at=? WHERE id=?",
                    (str(name), _now(), run_id))
        return int(cur.lastrowid)


def add_evidence(run_id: str, kind: str, path: str = "", sha256: str = "", meta: dict | None = None) -> None:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO engineering_evidence(run_id,kind,path,sha256,meta_json,created_at) VALUES (?,?,?,?,?,?)",
                    (run_id, str(kind), str(path), str(sha256), json.dumps(meta or {}, ensure_ascii=False), _now()))


def finish(run_id: str, status: str, failure_type: str = "", reason: str = "") -> dict:
    ensure_schema()
    if status not in TERMINAL:
        raise ValueError("invalid terminal status")
    if failure_type and failure_type not in FAILURE_TYPES:
        failure_type = "unknown"
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE engineering_runs SET status=?, failure_type=?, failure_reason=?, finished_at=?, updated_at=? WHERE id=?",
                    (status, failure_type or None, str(reason or "")[:2000], _now(), _now(), run_id))
        cur.execute("SELECT COUNT(*) FROM engineering_evidence WHERE run_id=?", (run_id,))
        ev = int(cur.fetchone()[0])
    return {"ok": True, "run_id": run_id, "status": status, "evidence_count": ev}


def get_run(run_id: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM engineering_runs WHERE id=?", (run_id,))
        row = cur.fetchone()
        if not row:
            return None
        run = dict(row)
        cur.execute("SELECT * FROM engineering_steps WHERE run_id=? ORDER BY seq", (run_id,))
        run["steps"] = [dict(r) for r in cur.fetchall()]
        cur.execute("SELECT * FROM engineering_evidence WHERE run_id=? ORDER BY id", (run_id,))
        run["evidence"] = [dict(r) for r in cur.fetchall()]
        return run


def classify_failure(stage: str, text: str) -> str:
    s = (str(stage) + " " + str(text)).lower()
    if "no module" in s or "not found" in s or "missing" in s:
        return "env_missing"
    if "hash mismatch" in s or "old exe" in s or "artifact" in s:
        return "artifact_mismatch"
    if "health" in s or "connection refused" in s:
        return "runtime_unhealthy"
    if "window" in s or "ui" in s:
        return "ui_missing"
    if "permission" in s or "access denied" in s:
        return "permission_denied"
    if "timeout" in s:
        return "timeout"
    if "disk" in s or "i/o" in s:
        return "io_error"
    if "build" in s or "pyinstaller" in s:
        return "build_failed"
    if "pytest" in s or "test" in s:
        return "test_failed"
    return "unknown"


def capabilities() -> dict:
    from pathlib import Path
    checks = {
        "python": bool(sys.executable),
        "pyinstaller": shutil.which("pyinstaller") is not None or (Path("venv312/Scripts/pyinstaller.exe").exists()),
        "zip": True,
        "windows_ui": os.name == "nt",
    }
    try:
        free = shutil.disk_usage(os.environ.get("SASES_DISK_PATH") or ".").free / (1024 ** 3)
    except Exception:
        free = 0
    checks["disk_free_gb"] = round(free, 1)
    checks["ok"] = all(bool(checks[k]) for k in ("python", "zip", "windows_ui")) and free >= 1
    return checks


def latest_succeeded() -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM engineering_runs WHERE status='succeeded' ORDER BY updated_at DESC LIMIT 1")
        row = cur.fetchone()
        return dict(row) if row else None


def release_ready(zip_path: str) -> dict:
    import hashlib
    p = Path(zip_path)
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    sha = h.hexdigest()
    run = latest_succeeded()
    if not run:
        return {"ok": False, "reason": "no successful engineering run", "zip_sha256": sha}
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM engineering_evidence WHERE run_id=? AND kind='package' ORDER BY id DESC LIMIT 1", (run["id"],))
        ev = cur.fetchone()
    if not ev:
        return {"ok": False, "reason": "no package evidence", "run_id": run["id"], "zip_sha256": sha}
    ev = dict(ev)
    if str(ev.get("path") or "") and Path(str(ev["path"])).resolve() != p.resolve():
        return {"ok": False, "reason": "package path mismatch", "run_id": run["id"],
                "evidence_path": ev.get("path"), "zip": str(p), "zip_sha256": sha}
    if str(ev.get("sha256") or "") != sha:
        return {"ok": False, "reason": "package hash mismatch", "run_id": run["id"],
                "evidence_sha256": ev.get("sha256"), "zip_sha256": sha}
    return {"ok": True, "run_id": run["id"], "zip_sha256": sha}


def recent_success(since_epoch: float) -> dict | None:
    run = latest_succeeded()
    if not run:
        return None
    try:
        from datetime import datetime
        ts = datetime.strptime(str(run.get("updated_at") or ""), "%Y-%m-%dT%H:%M:%S").timestamp()
        return run if ts >= float(since_epoch) - 2 else None
    except Exception:
        return None
