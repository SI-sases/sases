"""Node catalog API: official read-only nodes and user-owned nodes."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..db import db_cursor
from ..services import node_catalog_service

router = APIRouter(prefix="/node-catalog", tags=["node-catalog"])
security = HTTPBearer()


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> int:
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


def _sases_id(user_id: int) -> str:
    with db_cursor() as cur:
        cur.execute("SELECT sases_id FROM users WHERE id=?", (int(user_id),))
        row = cur.fetchone()
    return str(row["sases_id"]) if row else ""


class NodeCreate(BaseModel):
    slug: str
    title: str = ""
    description: str = ""
    config: dict = {}


class NodePatch(BaseModel):
    title: str | None = None
    description: str | None = None
    config: dict | None = None


class ForkBody(BaseModel):
    slug: str
    title: str = ""


@router.get("")
async def list_nodes(user_id: int = Depends(get_current_user)):
    sid = _sases_id(user_id)
    return {"nodes": node_catalog_service.list_nodes(sid)}


@router.get("/{node_uid}")
async def get_node(node_uid: str, user_id: int = Depends(get_current_user)):
    n = node_catalog_service.get_node(node_uid)
    if not n:
        raise HTTPException(status_code=404, detail="node not found")
    if n.get("scope") != "official" and n.get("owner_sases_id") != _sases_id(user_id):
        raise HTTPException(status_code=403, detail="not owner")
    return n


@router.post("")
async def create_node(body: NodeCreate, user_id: int = Depends(get_current_user)):
    try:
        return node_catalog_service.create_user_node(_sases_id(user_id), body.slug, body.title, body.description, body.config)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/{node_uid}")
async def patch_node(node_uid: str, body: NodePatch, user_id: int = Depends(get_current_user)):
    fields = body.model_dump(exclude_unset=True)
    try:
        return node_catalog_service.update_user_node(_sases_id(user_id), node_uid, fields)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="node not found") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.delete("/{node_uid}")
async def delete_node(node_uid: str, user_id: int = Depends(get_current_user)):
    try:
        node_catalog_service.delete_user_node(_sases_id(user_id), node_uid)
        return {"ok": True}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="node not found") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/{node_uid}/fork")
async def fork_node(node_uid: str, body: ForkBody, user_id: int = Depends(get_current_user)):
    try:
        return node_catalog_service.fork_official(_sases_id(user_id), node_uid, body.slug, body.title)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
