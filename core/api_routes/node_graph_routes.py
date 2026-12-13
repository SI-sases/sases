"""Node graph API, scoped to the authenticated owner."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..db import db_cursor
from ..services import node_graph_service, node_graph_intent_service, node_graph_run_service, node_chat_service

router = APIRouter(prefix="/node-graphs", tags=["node-graphs"])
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


class GraphBody(BaseModel):
    name: str = ""
    description: str = ""
    graph: dict = {}
    status: str = "draft"


class PatchBody(BaseModel):
    base_version: int
    ops: list = []


class IntentBody(BaseModel):
    request: str = ""
    attachments: list = []


class ChatMessageBody(BaseModel):
    role: str = "user"
    content: str = ""
    attachments: list = []


class ImportGraphBody(BaseModel):
    version: int = 1
    name: str = ""
    description: str = ""
    graph: dict = {}


class RunBody(BaseModel):
    dry_run: bool = True
    approve: bool = False
    max_cost: float | None = None


@router.get("")
async def list_graphs(user_id: int = Depends(_user)):
    return {"graphs": node_graph_service.list_graphs(_sid(user_id))}


@router.post("")
async def create_graph(body: GraphBody, user_id: int = Depends(_user)):
    try:
        return node_graph_service.create_graph(_sid(user_id), body.name, body.description, body.graph)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{graph_uid}/export")
async def export_graph(graph_uid: str, user_id: int = Depends(_user)):
    g = node_graph_service.get_graph(_sid(user_id), graph_uid)
    if not g:
        raise HTTPException(status_code=404, detail="graph not found")
    return {"format": "sasesgraph", "version": 1, "name": g.get("name") or "",
            "description": g.get("description") or "", "graph": g.get("graph") or {},
            "source_graph_uid": graph_uid}


@router.post("/import")
async def import_graph(body: ImportGraphBody, user_id: int = Depends(_user)):
    try:
        return node_graph_service.create_graph(_sid(user_id), body.name or "导入图", body.description, body.graph)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{graph_uid}/chat")
async def list_chat(graph_uid: str, user_id: int = Depends(_user)):
    try:
        return {"messages": node_chat_service.list_messages(_sid(user_id), graph_uid)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="graph not found") from exc


@router.post("/{graph_uid}/chat")
async def add_chat(graph_uid: str, body: ChatMessageBody, user_id: int = Depends(_user)):
    try:
        return node_chat_service.add(_sid(user_id), graph_uid, body.role, body.content, body.attachments)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="graph not found") from exc


@router.get("/{graph_uid}/results")
async def graph_results(graph_uid: str, user_id: int = Depends(_user)):
    g = node_graph_service.get_graph(_sid(user_id), graph_uid)
    if not g:
        raise HTTPException(status_code=404, detail="graph not found")
    return {"results": node_graph_run_service.get_results(graph_uid)}


@router.get("/{graph_uid}/quote")
async def quote_graph(graph_uid: str, user_id: int = Depends(_user)):
    g = node_graph_service.get_graph(_sid(user_id), graph_uid)
    if not g:
        raise HTTPException(status_code=404, detail="graph not found")
    return {"graph_uid": graph_uid, **node_graph_run_service.quote_graph(g.get("graph") or {})}


@router.get("/{graph_uid}/runs")
async def list_runs(graph_uid: str, user_id: int = Depends(_user)):
    return {"runs": node_graph_run_service.list_runs(user_id, graph_uid)}


@router.get("/{graph_uid}/runs/{run_id}")
async def get_run(graph_uid: str, run_id: str, user_id: int = Depends(_user)):
    r = node_graph_run_service.get_run(user_id, run_id)
    if not r or r.get("graph_uid") != graph_uid:
        raise HTTPException(status_code=404, detail="run not found")
    return r


@router.post("/{graph_uid}/run")
async def run_graph(graph_uid: str, body: RunBody, user_id: int = Depends(_user)):
    try:
        return await node_graph_run_service.run(user_id, _sid(user_id), graph_uid, body.dry_run, body.approve, body.max_cost)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="graph not found") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{graph_uid}/intent")
async def graph_intent(graph_uid: str, body: IntentBody, user_id: int = Depends(_user)):
    try:
        return await node_graph_intent_service.propose(user_id, _sid(user_id), graph_uid, body.request, body.attachments)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="graph not found") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{graph_uid}/patch")
async def patch_graph(graph_uid: str, body: PatchBody, user_id: int = Depends(_user)):
    try:
        return node_graph_service.apply_patch(_sid(user_id), graph_uid, body.base_version, body.ops)
    except node_graph_service.VersionConflict as exc:
        raise HTTPException(status_code=409, detail="version conflict") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="graph not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{graph_uid}")
async def get_graph(graph_uid: str, user_id: int = Depends(_user)):
    g = node_graph_service.get_graph(_sid(user_id), graph_uid)
    if not g:
        raise HTTPException(status_code=404, detail="graph not found")
    return g


@router.patch("/{graph_uid}")
async def update_graph(graph_uid: str, body: GraphBody, user_id: int = Depends(_user)):
    try:
        return node_graph_service.update_graph(_sid(user_id), graph_uid, body.model_dump(exclude_unset=True))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="graph not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{graph_uid}")
async def delete_graph(graph_uid: str, user_id: int = Depends(_user)):
    try:
        node_graph_service.delete_graph(_sid(user_id), graph_uid)
        return {"ok": True}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="graph not found") from exc
