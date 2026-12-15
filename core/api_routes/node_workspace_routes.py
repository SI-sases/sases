"""Local node workspace endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..db import db_cursor
from ..services import node_graph_service, node_workspace_service

router = APIRouter(prefix="/node-workspace", tags=["node-workspace"])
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


@router.get("/info")
async def info(user_id: int = Depends(_user)):
    return node_workspace_service.info(_sid(user_id))


@router.get("/manifests")
async def list_manifests(user_id: int = Depends(_user)):
    return {"manifests": node_workspace_service.list_manifests(_sid(user_id))}


class PublishBody(BaseModel):
    visibility: str = "public"
    allowed_callers: list[str] = []


class InvokeBody(BaseModel):
    params: dict = {}


@router.post("/invoke/{node_uid}")
async def invoke_node(node_uid: str, body: InvokeBody | None = None, user_id: int = Depends(_user)):
    try:
        return node_workspace_service.invoke_remote(node_uid, _sid(user_id), (body.params if body else {}))
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/invocation/{invocation_id}")
async def invocation(invocation_id: str, user_id: int = Depends(_user)):
    try:
        return node_workspace_service.invocation_status(invocation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="invocation not found") from exc


@router.get("/availability/{node_uid}")
async def availability(node_uid: str, user_id: int = Depends(_user)):
    try:
        return node_workspace_service.availability(node_uid)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="manifest not found") from exc


@router.get("/public-content/{node_uid}")
async def public_content(node_uid: str):
    try:
        return node_workspace_service.read_public_content(node_uid)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="content unavailable") from exc


@router.get("/content/{node_uid}")
async def content(node_uid: str, user_id: int = Depends(_user)):
    try:
        return node_workspace_service.read_content(_sid(user_id), node_uid)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail="manifest is private") from exc
    except KeyError as exc:
        raise HTTPException(status_code=409, detail="content unavailable on this node") from exc


@router.get("/manifests/{node_uid}")
async def get_manifest(node_uid: str, user_id: int = Depends(_user)):
    m = node_workspace_service.get_manifest(node_uid)
    if not m:
        raise HTTPException(status_code=404, detail="manifest not found")
    return m


@router.get("/recommend")
async def recommend(user_id: int = Depends(_user)):
    return {"items": node_workspace_service.recommend(_sid(user_id))}


@router.post("/graphs/{graph_uid}/publish")
async def publish_graph(graph_uid: str, body: PublishBody | None = None, user_id: int = Depends(_user)):
    sid = _sid(user_id)
    g = node_graph_service.get_graph(sid, graph_uid)
    if not g:
        raise HTTPException(status_code=404, detail="graph not found")
    try:
        return node_workspace_service.publish_graph(sid, graph_uid, g.get("graph") or {}, g.get("name") or "", int(g.get("version") or 1), (body.visibility if body else "public"), (body.allowed_callers if body else []))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/graphs/{graph_uid}/unpublish")
async def unpublish_graph(graph_uid: str, user_id: int = Depends(_user)):
    try:
        return node_workspace_service.unpublish_graph(_sid(user_id), graph_uid)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/graphs/{graph_uid}/export")
async def export_graph(graph_uid: str, user_id: int = Depends(_user)):
    sid = _sid(user_id)
    g = node_graph_service.get_graph(sid, graph_uid)
    if not g:
        raise HTTPException(status_code=404, detail="graph not found")
    try:
        return node_workspace_service.save_graph(sid, graph_uid, g.get("graph") or {}, g.get("name") or "", int(g.get("version") or 1))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
