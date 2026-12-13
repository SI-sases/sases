"""Unified node asset read API."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..db import db_cursor
from pydantic import BaseModel
from ..services import node_asset_service, feature_flag_service, node_catalog_service, node_asset_store

router = APIRouter(prefix="/node-assets", tags=["node-assets"])
security = HTTPBearer()


def _user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> int:
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


def _sid(user_id: int) -> str:
    with db_cursor() as cur:
        cur.execute("SELECT sases_id FROM users WHERE id=?", (int(user_id),))
        r = cur.fetchone()
    return str(r["sases_id"]) if r else ""


class ExternalBody(BaseModel):
    kind: str
    slug: str
    title: str = ""
    endpoint: str = ""
    stake: float = 0


@router.post("/external")
async def create_external(body: ExternalBody, user_id: int = Depends(_user)):
    if not feature_flag_service.all_flags().get("merchant_nodes"):
        raise HTTPException(status_code=403, detail="merchant_nodes disabled")
    try:
        return node_catalog_service.create_external_node(_sid(user_id), body.kind, body.slug, body.title, body.endpoint, body.stake)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/external/{node_uid}/approve")
async def approve_external(node_uid: str, request: Request, user_id: int = Depends(_user)):
    import os
    admin = os.environ.get("SASES_ADMIN_TOKEN", "").strip()
    if not admin or request.headers.get("X-SASES-Admin-Token", "") != admin:
        raise HTTPException(status_code=403, detail="admin token required")
    node_asset_store.approve(node_uid)
    return {"ok": True, "node_uid": node_uid}


@router.post("/rebuild")
async def rebuild(user_id: int = Depends(_user)):
    count = node_asset_service.rebuild_assets(_sid(user_id))
    return {"ok": True, "count": count}


@router.get("")
async def assets(user_id: int = Depends(_user)):
    return {"assets": node_asset_service.list_assets(_sid(user_id))}


@router.get("/{node_uid}")
async def asset(node_uid: str, user_id: int = Depends(_user)):
    a = node_asset_service.get_asset(_sid(user_id), node_uid)
    if not a:
        raise HTTPException(status_code=404, detail="asset not found")
    return a
