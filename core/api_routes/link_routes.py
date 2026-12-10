"""Peer-to-peer SASES Link API."""
from __future__ import annotations

import hmac
import os
import hashlib
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel

from core.auth_service import SECRET_KEY
from core.sases_link import store

router = APIRouter(prefix="/link", tags=["sases-link"])
security = HTTPBearer(auto_error=False)


def _user(credentials: HTTPAuthorizationCredentials | None = Depends(security)) -> int:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"])
        return int(payload.get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


def _peer(
    x_sases_node_manifest: str | None = Header(default=None, alias="X-SASES-Node-Manifest"),
    x_sases_link_token: str | None = Header(default=None, alias="X-SASES-Link-Token"),
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> str:
    expected = os.environ.get("SASES_LINK_TOKEN", "")
    if expected and x_sases_link_token and hmac.compare_digest(expected, x_sases_link_token):
        return _local_node()
    if x_sases_link_token:
        try:
            from core.db import db_cursor
            h = hashlib.sha256(x_sases_link_token.encode()).hexdigest()
            with db_cursor(commit=True) as cur:
                cur.execute("SELECT node_id FROM node_tokens WHERE token_hash=? AND revoked_at IS NULL", (h,))
                row = cur.fetchone()
                if row:
                    nid = row["node_id"] if isinstance(row, dict) else row[0]
                    cur.execute("UPDATE node_tokens SET last_seen_at=? WHERE token_hash=?", (datetime.utcnow().isoformat(), h))
                    return str(nid)
        except Exception:
            pass
    if x_sases_node_manifest:
        from core.api_routes.node_routes import _manifest_node
        payload, _node = _manifest_node(x_sases_node_manifest)
        return str(payload.get("node_id"))
    if credentials is not None:
        try:
            payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"])
            int(payload.get("sub"))
            return _local_node()
        except (JWTError, ValueError):
            pass
    raise HTTPException(status_code=401, detail="Not authenticated")


def _local_node() -> str:
    return os.environ.get("SASES_NODE_ID") or "local"


class HelloBody(BaseModel):
    peer_id: str
    node_id: str
    base_url: str = ""
    capabilities: list[str] = []


class SendBody(BaseModel):
    to: str
    action: str
    payload: dict | None = None
    idempotency_key: str | None = None
    timeout_sec: int = 300


class AckBody(BaseModel):
    msg_id: str
    status: str
    result: dict | None = None
    error: str | None = None


@router.post("/hello")
def hello(body: HelloBody, _: str = Depends(_peer)):
    return store.hello(body.peer_id, body.node_id, body.base_url, body.capabilities)


@router.get("/peers")
def peers(_: str = Depends(_peer)):
    return {"peers": store.list_peers()}


@router.post("/send")
def send(body: SendBody, sender: str = Depends(_peer)):
    try:
        return store.enqueue(sender, body.to, body.action, body.payload,
                             body.idempotency_key, body.timeout_sec)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/inbox")
def inbox(receiver: str | None = None, limit: int = 50, me: str = Depends(_peer)):
    return {"messages": store.inbox(receiver or me, limit)}


@router.get("/audit")
def audit(limit: int = 100, _: str = Depends(_peer)):
    return {"audit": store.list_audit(limit)}


@router.get("/messages")
def messages(peer_id: str | None = None, limit: int = 50, _: str = Depends(_peer)):
    return {"messages": store.list_messages(peer_id, limit)}


@router.post("/ack")
def ack(body: AckBody, _: str = Depends(_peer)):
    try:
        return store.ack(body.msg_id, body.status, body.result, body.error, actor=_ )
    except KeyError:
        raise HTTPException(status_code=404, detail="message not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

class PairStartBody(BaseModel):
    node_id: str = ""


class PairClaimBody(BaseModel):
    code: str
    node_id: str


def _ensure_pair_tables():
    from core.db import db_cursor
    with db_cursor(commit=True) as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS link_pair_codes (code_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, node_id TEXT DEFAULT '', created_at TEXT NOT NULL, expires_at TEXT NOT NULL, used_at TEXT)")
        cur.execute("CREATE TABLE IF NOT EXISTS node_tokens (node_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, token_hash TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, expires_at TEXT, revoked_at TEXT, last_seen_at TEXT)")


@router.post("/pair/start")
def pair_start(body: PairStartBody, user_id: int = Depends(_user)):
    _ensure_pair_tables()
    code = secrets.token_hex(4).upper()
    now = datetime.utcnow()
    h = hashlib.sha256(code.encode()).hexdigest()
    from core.db import db_cursor
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO link_pair_codes(code_hash,user_id,node_id,created_at,expires_at) VALUES(?,?,?,?,?)",
                    (h, user_id, body.node_id, now.isoformat(), (now + timedelta(minutes=10)).isoformat()))
    return {"code": code, "expires_in": 600}


@router.post("/pair/claim")
def pair_claim(body: PairClaimBody):
    _ensure_pair_tables()
    if not body.code or not body.node_id:
        raise HTTPException(status_code=400, detail="code and node_id required")
    h = hashlib.sha256(body.code.strip().upper().encode()).hexdigest()
    from core.db import db_cursor
    now = datetime.utcnow()
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT user_id,node_id,expires_at,used_at FROM link_pair_codes WHERE code_hash=?", (h,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="invalid code")
        uid = row["user_id"] if isinstance(row, dict) else row[0]
        bound = row["node_id"] if isinstance(row, dict) else row[1]
        exp = row["expires_at"] if isinstance(row, dict) else row[2]
        used = row["used_at"] if isinstance(row, dict) else row[3]
        if used or (bound and bound != body.node_id) or str(exp) < now.isoformat():
            raise HTTPException(status_code=400, detail="code expired or already used")
        token = secrets.token_urlsafe(32)
        th = hashlib.sha256(token.encode()).hexdigest()
        cur.execute("UPDATE link_pair_codes SET used_at=? WHERE code_hash=?", (now.isoformat(), h))
        cur.execute("INSERT INTO node_tokens(node_id,user_id,token_hash,created_at) VALUES(?,?,?,?) ON CONFLICT(node_id) DO UPDATE SET token_hash=excluded.token_hash,user_id=excluded.user_id,created_at=excluded.created_at,revoked_at=NULL",
                    (body.node_id, uid, th, now.isoformat()))
    return {"node_id": body.node_id, "token": token}


@router.post("/node/revoke")
def revoke_node(body: PairStartBody, user_id: int = Depends(_user)):
    _ensure_pair_tables()
    from core.db import db_cursor
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE node_tokens SET revoked_at=? WHERE node_id=? AND user_id=?", (datetime.utcnow().isoformat(), body.node_id, user_id))
    return {"ok": True, "node_id": body.node_id}

