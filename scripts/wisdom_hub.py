"""Standalone Wisdom directory service.

Stores only signed node manifests. Graph content and execution stay on the
publishing node. Run on an HZ service node behind the public gateway; the GZ
WireGuard peer is an ordinary client, not a service host.

    python scripts/wisdom_hub.py

Environment:
    SASES_WISDOM_BIND   default 127.0.0.1
    SASES_WISDOM_PORT   default 8113
    SASES_WISDOM_DB     default data/wisdom_directory.db
    SASES_WISDOM_TOKEN  optional; otherwise data/wisdom.token
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import sys
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _db_path() -> Path:
    path = Path(os.environ.get("SASES_WISDOM_DB", "") or (ROOT / "data" / "wisdom_directory.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _token() -> str:
    if os.environ.get("SASES_WISDOM_TOKEN", "").strip():
        return os.environ["SASES_WISDOM_TOKEN"].strip()
    path = ROOT / "data" / "wisdom.token"
    if path.is_file():
        return path.read_text(encoding="utf-8").strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    path.write_text(token, encoding="utf-8")
    return token


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_db_path()))
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS directory_manifests(
        node_uid TEXT PRIMARY KEY,
        owner_sases_id TEXT NOT NULL,
        graph_uid TEXT NOT NULL,
        title TEXT NOT NULL DEFAULT '',
        node_type TEXT NOT NULL DEFAULT 'user',
        version INTEGER NOT NULL DEFAULT 1,
        content_hash TEXT NOT NULL DEFAULT '',
        visibility TEXT NOT NULL DEFAULT 'public',
        availability TEXT NOT NULL DEFAULT 'local',
        signature TEXT NOT NULL DEFAULT '',
        public_key TEXT NOT NULL DEFAULT '',
        manifest_json TEXT NOT NULL DEFAULT '{}',
        published INTEGER NOT NULL DEFAULT 1,
        updated_at TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS directory_nodes(
        node_id TEXT PRIMARY KEY,
        last_seen REAL NOT NULL DEFAULT 0
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS directory_invocations(
        id TEXT PRIMARY KEY,
        node_uid TEXT NOT NULL,
        owner_sases_id TEXT NOT NULL,
        caller_sases_id TEXT NOT NULL DEFAULT '',
        graph_uid TEXT NOT NULL DEFAULT '',
        params_json TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'queued',
        result_json TEXT NOT NULL DEFAULT '',
        error TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""")
    return conn


def _row(row: sqlite3.Row) -> dict:
    data = dict(row)
    try:
        data.pop("manifest_json", None)
        manifest = json.loads(row["manifest_json"] or "{}")
    except Exception:
        manifest = {}
    data["manifest"] = manifest
    data["published"] = bool(data.get("published"))
    return data


app = FastAPI(title="SASES Wisdom Directory")


@app.get("/wisdom/health")
def health():
    with _connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM directory_manifests WHERE published=1").fetchone()[0]
    return {"ok": True, "published": int(count), "service": "wisdom"}


@app.get("/wisdom/directory")
def directory(limit: int = 50):
    limit = max(1, min(int(limit), 200))
    now = time.time()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM directory_manifests WHERE published=1 AND visibility='public' "
            "ORDER BY updated_at DESC LIMIT ?", (limit,)
        ).fetchall()
        items = []
        for row in rows:
            item = _row(row)
            node_id = str((item.get("manifest") or {}).get("node_id") or "")
            item["online"] = False
            if node_id:
                seen = conn.execute("SELECT last_seen FROM directory_nodes WHERE node_id=?", (node_id,)).fetchone()
                item["online"] = bool(seen and now - float(seen["last_seen"] or 0) <= 60)
            items.append(item)
    return {"items": items}


@app.post("/wisdom/invoke")
async def invoke_remote_node(request: Request):
    supplied = request.headers.get("X-SASES-Wisdom-Token", "")
    if not supplied or not secrets.compare_digest(supplied, _token()):
        raise HTTPException(status_code=401, detail="wisdom token required")
    body = await request.json()
    node_uid = str((body or {}).get("node_uid") or "")
    caller = str((body or {}).get("caller_sases_id") or "")
    params = (body or {}).get("params") or {}
    if not node_uid:
        raise HTTPException(status_code=400, detail="node_uid required")
    if not caller:
        raise HTTPException(status_code=400, detail="caller_sases_id required")
    if len(json.dumps(params, ensure_ascii=False).encode("utf-8")) > 65536:
        raise HTTPException(status_code=413, detail="params too large")
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with _connect() as conn:
        manifest = conn.execute(
            "SELECT owner_sases_id,graph_uid,manifest_json FROM directory_manifests "
            "WHERE node_uid=? AND published=1", (node_uid,)
        ).fetchone()
        if not manifest:
            raise HTTPException(status_code=404, detail="published node not found")
        try:
            manifest_data = json.loads(manifest["manifest_json"] or "{}")
        except Exception:
            manifest_data = {}
        visibility = str(manifest_data.get("visibility") or "public")
        allowed_callers = manifest_data.get("allowed_callers") or []
        if visibility == "private" and caller != manifest["owner_sases_id"]:
            raise HTTPException(status_code=403, detail="manifest is private")
        if isinstance(allowed_callers, list) and allowed_callers and caller not in allowed_callers:
            raise HTTPException(status_code=403, detail="caller not allowed")
        node_id = str(manifest_data.get("node_id") or "")
        if node_id:
            seen = conn.execute("SELECT last_seen FROM directory_nodes WHERE node_id=?", (node_id,)).fetchone()
            if not seen or time.time() - float(seen["last_seen"] or 0) > 90:
                raise HTTPException(status_code=503, detail="owner node offline")
        queued = conn.execute(
            "SELECT COUNT(*) AS n FROM directory_invocations WHERE owner_sases_id=? AND status='queued'",
            (manifest["owner_sases_id"],)
        ).fetchone()
        if queued and int(queued["n"]) >= 100:
            raise HTTPException(status_code=429, detail="too many queued invocations")
        invocation_id = "inv_" + secrets.token_hex(10)
        conn.execute(
            """INSERT INTO directory_invocations(id,node_uid,owner_sases_id,caller_sases_id,graph_uid,params_json,status,created_at,updated_at)
               VALUES(?,?,?,?,?,?,'queued',?,?)""",
            (invocation_id, node_uid, manifest["owner_sases_id"], caller, manifest["graph_uid"],
             json.dumps(params, ensure_ascii=False), now, now)
        )
        conn.commit()
    return {"ok": True, "invocation_id": invocation_id, "status": "queued"}


@app.post("/wisdom/node/poll")
async def poll_remote_invocations(request: Request):
    supplied = request.headers.get("X-SASES-Wisdom-Token", "")
    if not supplied or not secrets.compare_digest(supplied, _token()):
        raise HTTPException(status_code=401, detail="wisdom token required")
    body = await request.json()
    owner = str((body or {}).get("owner_sases_id") or "")
    if not owner:
        raise HTTPException(status_code=400, detail="owner_sases_id required")
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM directory_invocations WHERE owner_sases_id=? AND status='queued' ORDER BY rowid LIMIT 10",
            (owner,)
        ).fetchall()
        ids = [r["id"] for r in rows]
        if ids:
            conn.executemany("UPDATE directory_invocations SET status='claimed',updated_at=? WHERE id=?",
                             [(now, i) for i in ids])
        conn.commit()
        return {"invocations": [dict(r) for r in rows]}


@app.post("/wisdom/node/result")
async def report_remote_result(request: Request):
    supplied = request.headers.get("X-SASES-Wisdom-Token", "")
    if not supplied or not secrets.compare_digest(supplied, _token()):
        raise HTTPException(status_code=401, detail="wisdom token required")
    body = await request.json()
    invocation_id = str((body or {}).get("id") or "")
    if not invocation_id:
        raise HTTPException(status_code=400, detail="id required")
    error = str((body or {}).get("error") or "")
    result = (body or {}).get("result")
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with _connect() as conn:
        conn.execute(
            "UPDATE directory_invocations SET status=?,result_json=?,error=?,updated_at=? WHERE id=?",
            ("failed" if error else "completed", json.dumps(result, ensure_ascii=False), error,
             now, invocation_id)
        )
        conn.commit()
    return {"ok": True}


@app.get("/wisdom/invoke/{invocation_id}")
def get_invocation(invocation_id: str, request: Request):
    supplied = request.headers.get("X-SASES-Wisdom-Token", "")
    if not supplied or not secrets.compare_digest(supplied, _token()):
        raise HTTPException(status_code=401, detail="wisdom token required")
    with _connect() as conn:
        row = conn.execute("SELECT * FROM directory_invocations WHERE id=?", (invocation_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="invocation not found")
    return dict(row)


@app.get("/wisdom/invocations")
def list_invocations(owner_sases_id: str = "", limit: int = 50, request: Request = None):
    supplied = request.headers.get("X-SASES-Wisdom-Token", "") if request else ""
    if not supplied or not secrets.compare_digest(supplied, _token()):
        raise HTTPException(status_code=401, detail="wisdom token required")
    limit = max(1, min(int(limit), 200))
    with _connect() as conn:
        if owner_sases_id:
            rows = conn.execute(
                "SELECT * FROM directory_invocations WHERE owner_sases_id=? ORDER BY rowid DESC LIMIT ?",
                (owner_sases_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM directory_invocations ORDER BY rowid DESC LIMIT ?", (limit,)
            ).fetchall()
    return {"items": [dict(r) for r in rows]}


@app.post("/wisdom/node/heartbeat")
async def node_heartbeat(request: Request):
    supplied = request.headers.get("X-SASES-Wisdom-Token", "")
    if not supplied or not secrets.compare_digest(supplied, _token()):
        raise HTTPException(status_code=401, detail="wisdom token required")
    body = await request.json()
    node_id = str((body or {}).get("node_id") or "")
    if not node_id:
        raise HTTPException(status_code=400, detail="node_id required")
    with _connect() as conn:
        conn.execute("INSERT INTO directory_nodes(node_id,last_seen) VALUES(?,?) "
                     "ON CONFLICT(node_id) DO UPDATE SET last_seen=excluded.last_seen",
                     (node_id, time.time()))
        conn.commit()
    return {"ok": True, "node_id": node_id}


@app.post("/wisdom/directory/manifest")
async def publish_manifest(request: Request):
    supplied = request.headers.get("X-SASES-Wisdom-Token", "")
    if not supplied or not secrets.compare_digest(supplied, _token()):
        raise HTTPException(status_code=401, detail="wisdom token required")
    body = await request.json()
    manifest = body.get("manifest") if isinstance(body, dict) else None
    if not isinstance(manifest, dict):
        raise HTTPException(status_code=400, detail="manifest required")
    node_uid = str(manifest.get("node_uid") or "")
    owner = str(manifest.get("owner_sases_id") or "")
    graph_uid = str(manifest.get("graph_uid") or "")
    if not node_uid or not owner or not graph_uid:
        raise HTTPException(status_code=400, detail="node_uid, owner_sases_id, graph_uid required")
    if manifest.get("signature") and manifest.get("public_key"):
        try:
            from core.services.node_workspace_service import verify_manifest
        except Exception:
            def verify_manifest(item: dict) -> bool:
                from core.node import identity
                body = {k: v for k, v in item.items() if k not in ("signature", "public_key", "node_id")}
                raw = json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")
                return identity.verify(str(item.get("public_key")), str(item.get("signature")), raw)
        if not verify_manifest(manifest):
            raise HTTPException(status_code=400, detail="invalid manifest signature")
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with _connect() as conn:
        conn.execute(
            """INSERT INTO directory_manifests(node_uid,owner_sases_id,graph_uid,title,node_type,version,
               content_hash,visibility,availability,signature,public_key,manifest_json,published,updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,1,?)
               ON CONFLICT(node_uid) DO UPDATE SET owner_sases_id=excluded.owner_sases_id,
               graph_uid=excluded.graph_uid,title=excluded.title,node_type=excluded.node_type,
               version=excluded.version,content_hash=excluded.content_hash,visibility=excluded.visibility,
               availability=excluded.availability,signature=excluded.signature,public_key=excluded.public_key,
               manifest_json=excluded.manifest_json,published=1,updated_at=excluded.updated_at""",
            (node_uid, owner, graph_uid, str(manifest.get("title") or node_uid),
             str(manifest.get("node_type") or "user"), int(manifest.get("version") or 1),
             str(manifest.get("content_hash") or ""), str(manifest.get("visibility") or "public"),
             str(manifest.get("availability") or "local"), str(manifest.get("signature") or ""),
             str(manifest.get("public_key") or ""), json.dumps(manifest, ensure_ascii=False), now)
        )
        conn.commit()
    return {"ok": True, "node_uid": node_uid}


@app.post("/wisdom/directory/unpublish")
async def unpublish_manifest(request: Request):
    supplied = request.headers.get("X-SASES-Wisdom-Token", "")
    if not supplied or not secrets.compare_digest(supplied, _token()):
        raise HTTPException(status_code=401, detail="wisdom token required")
    body = await request.json()
    node_uid = str((body or {}).get("node_uid") or "")
    if not node_uid:
        raise HTTPException(status_code=400, detail="node_uid required")
    with _connect() as conn:
        conn.execute("UPDATE directory_manifests SET published=0,updated_at=? WHERE node_uid=?",
                     (time.strftime("%Y-%m-%dT%H:%M:%S"), node_uid))
        conn.commit()
    return {"ok": True, "node_uid": node_uid}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=os.environ.get("SASES_WISDOM_BIND", "127.0.0.1"),
                port=int(os.environ.get("SASES_WISDOM_PORT", "8113")),
                log_level="warning", access_log=False)
