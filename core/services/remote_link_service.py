"""Minimal remote-link pairing orchestration.

One remote_link owns: node, device, grant, manifest and node token.
The UI should only need a short code and an approve action.
"""
from __future__ import annotations

import hashlib
import secrets
import time
from datetime import datetime, timedelta

from core.db import db_cursor
from core import node_identity as ni
from . import device_command_service, device_grant_service


def remote_id_for(node_id):
    n = int(hashlib.sha256(str(node_id).encode()).hexdigest(), 16) % 900000000 + 100000000
    s = str(n)
    return s[:3] + " " + s[3:6] + " " + s[6:]


def _now():
    return datetime.utcnow().isoformat()


def ensure_schema():
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS remote_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code_hash TEXT UNIQUE,
            poll_hash TEXT,
            remote_id TEXT,
            owner_user_id INTEGER NOT NULL,
            controller_user_id INTEGER,
            node_id TEXT NOT NULL,
            device_id TEXT,
            node_pubkey TEXT,
            manifest TEXT,
            grant_id INTEGER,
            node_token_hash TEXT,
            node_token_plain TEXT,
            status TEXT NOT NULL DEFAULT 'waiting',
            scope TEXT NOT NULL DEFAULT 'task',
            created_at TEXT NOT NULL,
            approved_at TEXT,
            expires_at TEXT,
            revoked_at TEXT)""")
        cols = {r[1] for r in cur.execute("PRAGMA table_info(remote_links)").fetchall()}
        if "node_token_plain" not in cols:
            cur.execute("ALTER TABLE remote_links ADD COLUMN node_token_plain TEXT")
        if "remote_id" not in cols:
            cur.execute("ALTER TABLE remote_links ADD COLUMN remote_id TEXT")
        cur.execute("""CREATE TABLE IF NOT EXISTS remote_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            link_id INTEGER NOT NULL,
            task_id TEXT UNIQUE,
            goal TEXT,
            status TEXT NOT NULL DEFAULT 'queued',
            run_id TEXT,
            result TEXT,
            error_code TEXT,
            created_at TEXT NOT NULL,
            finished_at TEXT)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS remote_profiles (
            user_id INTEGER NOT NULL,
            node_id TEXT NOT NULL,
            remote_id TEXT,
            allow_remote INTEGER NOT NULL DEFAULT 0,
            code_mode TEXT NOT NULL DEFAULT 'temp',
            secret_hash TEXT,
            updated_at TEXT,
            PRIMARY KEY (user_id, node_id))""")


def create_code(owner_user_id, node_id, node_pubkey):
    ensure_schema()
    code = f"{secrets.randbelow(900000) + 100000}"
    poll = secrets.token_urlsafe(24)
    now = datetime.utcnow()
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO remote_links(code_hash,poll_hash,remote_id,owner_user_id,node_id,node_pubkey,created_at,expires_at) VALUES(?,?,?,?,?,?,?,?)",
                    (hashlib.sha256(code.encode()).hexdigest(), hashlib.sha256(poll.encode()).hexdigest(), remote_id_for(node_id),
                     int(owner_user_id), str(node_id), str(node_pubkey), now.isoformat(),
                     (now + timedelta(minutes=10)).isoformat()))
        link_id = cur.lastrowid
    return {"link_id": link_id, "remote_id": remote_id_for(node_id), "code": code, "poll_token": poll, "expires_in": 600}


def request(code, controller_user_id):
    ensure_schema()
    h = hashlib.sha256((code or "").strip().encode()).hexdigest()
    now = datetime.utcnow().isoformat()
    with db_cursor(commit=True) as cur:
        row = cur.execute("SELECT * FROM remote_links WHERE code_hash=?", (h,)).fetchone()
        if not row:
            raise ValueError("invalid code")
        if row["status"] != "waiting" or row["expires_at"] < now:
            raise ValueError("code expired or used")
        cur.execute("UPDATE remote_links SET controller_user_id=?, status='pending_approval' WHERE id=?",
                    (int(controller_user_id), int(row["id"])))
        return {"link_id": row["id"], "status": "pending_approval", "node_id": row["node_id"]}


def approve(link_id, owner_user_id, scope="task"):
    ensure_schema()
    with db_cursor(commit=True) as cur:
        row = cur.execute("SELECT * FROM remote_links WHERE id=? AND owner_user_id=?",
                          (int(link_id), int(owner_user_id))).fetchone()
        if not row:
            raise ValueError("link not found")
        if row["status"] != "pending_approval":
            raise ValueError("link not pending")
        controller = int(row["controller_user_id"] or 0)
        if not controller:
            raise ValueError("controller missing")
        node_id = row["node_id"]
        pub = row["node_pubkey"]
        node = ni.get_node(node_id)
        if not node:
            node = ni.create_node(user_id=owner_user_id, profile="edge", ed25519_pubkey=pub, node_id=node_id)
        manifest = ni.issue_manifest(node_id)
        device_command_service.register(owner_user_id, node_id, node_id, "desktop")
        cur.execute("INSERT OR IGNORE INTO device_bindings(user_id,device_fingerprint,activated_at) VALUES(?,?,?)",
                    (int(owner_user_id), str(node_id), _now()))
        # grant() uses its own connection; commit the binding first.
        cur.connection.commit()
        grant = device_grant_service.grant(owner_user_id, node_id, controller,
                                           ["control", "view", "feedback"], None)
        token = secrets.token_urlsafe(32)
        cur.execute("UPDATE remote_links SET status='active', scope=?, device_id=?, manifest=?, grant_id=?, node_token_hash=?, node_token_plain=?, approved_at=? WHERE id=?",
                    (scope, node_id, manifest, int(grant["id"]), hashlib.sha256(token.encode()).hexdigest(), token, _now(), int(link_id)))
        return {"link_id": int(link_id), "node_id": node_id, "grant_id": int(grant["id"]),
                "manifest": manifest, "node_token": token, "status": "active"}


def status(link_id, controller_user_id):
    ensure_schema()
    with db_cursor() as cur:
        row = cur.execute("SELECT * FROM remote_links WHERE id=? AND controller_user_id=?",
                          (int(link_id), int(controller_user_id))).fetchone()
    if not row:
        raise ValueError("link not found")
    return {k: row[k] for k in ("id", "node_id", "device_id", "status", "scope", "grant_id")}


def poll(poll_token):
    """B fetches manifest/node_token exactly once using its poll secret."""
    ensure_schema()
    h = hashlib.sha256((poll_token or "").encode()).hexdigest()
    with db_cursor(commit=True) as cur:
        row = cur.execute("SELECT * FROM remote_links WHERE poll_hash=?", (h,)).fetchone()
        if not row:
            raise ValueError("invalid poll token")
        if row["status"] != "active":
            return {"status": row["status"]}
        token = row["node_token_plain"] or ""
        cur.execute("UPDATE remote_links SET node_token_plain=NULL WHERE id=?", (int(row["id"]),))
        return {"status": "active", "node_id": row["node_id"], "manifest": row["manifest"],
                "node_token": token, "grant_id": row["grant_id"], "scope": row["scope"]}


def get_profile(user_id, node_id):
    ensure_schema()
    rid = remote_id_for(node_id)
    with db_cursor(commit=True) as cur:
        row = cur.execute("SELECT * FROM remote_profiles WHERE user_id=? AND node_id=?", (int(user_id), str(node_id))).fetchone()
        if not row:
            cur.execute("INSERT INTO remote_profiles(user_id,node_id,remote_id,updated_at) VALUES(?,?,?,?)",
                        (int(user_id), str(node_id), rid, _now()))
            row = cur.execute("SELECT * FROM remote_profiles WHERE user_id=? AND node_id=?", (int(user_id), str(node_id))).fetchone()
        data = dict(row)
    data["remote_id"] = data.get("remote_id") or rid
    data["allow_remote"] = bool(data.get("allow_remote"))
    data.pop("secret_hash", None)
    return data


def set_profile(user_id, node_id, allow_remote=None, code_mode=None, secret=None):
    ensure_schema()
    prof = get_profile(user_id, node_id)
    mode = code_mode or prof.get("code_mode") or "temp"
    if mode not in ("temp", "custom", "both"):
        raise ValueError("invalid code_mode")
    secret_hash = prof.get("secret_hash") if False else None
    if secret is not None:
        secret_hash = hashlib.sha256(str(secret).encode()).hexdigest() if secret else None
    with db_cursor(commit=True) as cur:
        if allow_remote is None:
            allow_remote = 1 if prof.get("allow_remote") else 0
        if secret_hash is None:
            row = cur.execute("SELECT secret_hash FROM remote_profiles WHERE user_id=? AND node_id=?", (int(user_id), str(node_id))).fetchone()
            secret_hash = row["secret_hash"] if row else None
        cur.execute("UPDATE remote_profiles SET allow_remote=?, code_mode=?, secret_hash=?, remote_id=?, updated_at=? WHERE user_id=? AND node_id=?",
                    (1 if allow_remote else 0, mode, secret_hash, remote_id_for(node_id), _now(), int(user_id), str(node_id)))
    return get_profile(user_id, node_id)


def lookup(remote_id):
    ensure_schema()
    key = str(remote_id or "").replace(" ", "").strip()
    if not key:
        raise ValueError("remote_id required")
    with db_cursor() as cur:
        row = cur.execute("SELECT remote_id,node_id,user_id FROM remote_profiles WHERE replace(remote_id,' ','')=?", (key,)).fetchone()
    if not row:
        return {"exists": False}
    return {"exists": True, "remote_id": row["remote_id"], "node_id": row["node_id"]}
