from fastapi import APIRouter
import subprocess, os, sqlite3
from .. import credit_protocol

router = APIRouter()


def _git(args):
    last = None
    for exe in (r"C:\Program Files\Git\bin\git.exe", "git", "/usr/bin/git"):
        try:
            return subprocess.check_output([exe] + args, cwd=os.getcwd(), text=True,
                                           stderr=subprocess.DEVNULL).strip()
        except Exception as e:
            last = e
    raise last or RuntimeError("git unavailable")


@router.get("/system/capacity")
def get_capacity():
    from ..services.capacity_service import profile
    return profile()


def _build_info():
    """Read build metadata, falling back to client_version.json.

    Legacy updates replaced code roots but not always BUILD_INFO.json, which
    made /version report the old commit even though the new code was running.
    """
    import json
    from pathlib import Path
    path = os.environ.get("SASES_BUILD_INFO", "/app/BUILD_INFO.json")
    try:
        p = Path(path)
        if not p.exists():
            p = Path("BUILD_INFO.json")
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        commit = str(data.get("commit") or "")
        built_at = str(data.get("built_at") or "")
        try:
            cv = json.loads(Path("client_version.json").read_text(encoding="utf-8-sig"))
            updated_at = str(cv.get("updated_at") or "")
            build = str(cv.get("build") or cv.get("version") or "")
            # Legacy updates may leave an older BUILD_INFO behind.
            if build and updated_at and (not commit or updated_at > built_at):
                return build, str(cv.get("channel") or "client")
        except Exception:
            pass
        if commit:
            return commit, str(data.get("branch") or "")
    except Exception:
        pass
    try:
        cv = json.loads(Path("client_version.json").read_text(encoding="utf-8-sig"))
        version = str(cv.get("version") or "")
        build = str(cv.get("build") or "")
        return build or version, str(cv.get("channel") or "client")
    except Exception:
        return "", ""


@router.get("/version")
def get_version():
    commit, branch = _build_info()
    if not commit:
        try:
            commit = _git(["rev-parse", "--short", "HEAD"])
        except Exception:
            commit = "unknown"
    if not branch:
        try:
            branch = _git(["rev-parse", "--abbrev-ref", "HEAD"])
        except Exception:
            branch = "unknown"
    db_path = os.environ.get("SASES_DB_PATH", "users.db")
    schema = "unknown"
    schema_version = 0
    try:
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [r[0] for r in cur.fetchall()]
        schema = f"tables:{len(tables)}"
        try:
            from ..migrations import current_version
            schema_version = current_version(conn)
        except Exception:
            pass
        conn.close()
    except Exception:
        pass
    return {
        "commit": commit,
        "branch": branch,
        "schema": schema,
        "schema_version": schema_version,
        "node_id": os.environ.get("SASES_NODE_ID", "unknown"),
        "port": os.environ.get("SASES_PORT", "8001"),
        "credit_protocol": credit_protocol.PROTOCOL,
        "credit_rules_hash": credit_protocol.RULES_HASH,
    }


def _static_manifest() -> dict:
    from pathlib import Path
    default_path = "/app/static_manifest.json"
    if not Path(default_path).exists():
        default_path = "data/static_manifest.json"
    path = Path(os.environ.get("SASES_STATIC_MANIFEST", default_path))
    try:
        import json
        data = json.loads(path.read_text(encoding="utf-8"))
        return {"ok": True, "files": len(data.get("files") or {})}
    except Exception:
        return {"ok": False, "files": 0}


@router.get("/health")
def health():
    """Lightweight liveness/readiness probe for cron and uptime checks."""
    db_path = os.environ.get("SASES_DB_PATH", "users.db")
    db_ok = False
    tables = 0
    schema_version = 0
    error = None
    try:
        conn = sqlite3.connect(db_path, timeout=3)
        db_ok = conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        tables = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        try:
            from ..migrations import current_version
            schema_version = current_version(conn)
        except Exception:
            pass
        conn.close()
    except Exception as exc:
        error = str(exc)
    try:
        from ..services import avatar_moderation
        moderation = avatar_moderation.status()
    except Exception:
        moderation = {"ready": False}
    return {
        "ok": db_ok,
        "db": "ok" if db_ok else "error",
        "tables": tables,
        "schema_version": schema_version,
        "node_id": os.environ.get("SASES_NODE_ID", "unknown"),
        "version": os.environ.get("SASES_VERSION", "unknown"),
        "credit_protocol": credit_protocol.PROTOCOL,
        "error": error,
        "avatar_moderation": moderation,
        "static_manifest": _static_manifest(),
    }


@router.post("/version/check-update")
def check_update():
    import subprocess
    has_update = False
    local_hash = ""
    remote_hash = ""
    try:
        subprocess.run([r"C:\Program Files\Git\bin\git.exe", "fetch", "origin"], cwd=os.getcwd(), capture_output=True, timeout=30)
        local_hash = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=os.getcwd(), text=True).strip()
        remote_hash = subprocess.check_output(["git", "rev-parse", "origin/main"], cwd=os.getcwd(), text=True).strip()
        has_update = local_hash != remote_hash
    except Exception as e:
        return {"success": False, "error": str(e)}
    return {"has_update": has_update, "local": local_hash[:7], "remote": remote_hash[:7]}
