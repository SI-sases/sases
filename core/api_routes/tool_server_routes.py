"""Tool server registry API."""
import os
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..db import db_cursor
from ..services import tool_server_service, tool_result_service

router = APIRouter(prefix="/tool-servers", tags=["tool-servers"])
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


class RegisterBody(BaseModel):
    name: str
    public_key: str = ""
    endpoint: str = ""
    capabilities: list = []
    stake: float = 0


class TrustBody(BaseModel):
    trust_level: str
    stake: float | None = None


class ResultBody(BaseModel):
    task_id: str
    payload: dict = {}
    signature: str = ""


@router.get("")
async def list_servers(capability: str = "", user_id: int = Depends(_user)):
    return {"servers": tool_server_service.list_servers(capability)}


@router.get("/{server_id}")
async def get_server(server_id: str, user_id: int = Depends(_user)):
    s = tool_server_service.get(server_id)
    if not s:
        raise HTTPException(status_code=404, detail="server not found")
    return s


@router.post("")
async def register(body: RegisterBody, user_id: int = Depends(_user)):
    try:
        return tool_server_service.register(_sid(user_id), body.name, body.public_key, body.endpoint, body.capabilities, body.stake)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{server_id}/results")
async def submit_result(server_id: str, body: ResultBody, user_id: int = Depends(_user)):
    try:
        return tool_result_service.submit(server_id, body.task_id, body.payload, body.signature)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="server not found") from exc


@router.get("/results/{task_id}/quorum")
async def result_quorum(task_id: str, min_matches: int = 2, user_id: int = Depends(_user)):
    return tool_result_service.quorum(task_id, min_matches)


@router.post("/{server_id}/trust")
async def set_trust(server_id: str, body: TrustBody, request: Request, user_id: int = Depends(_user)):
    admin = os.environ.get("SASES_ADMIN_TOKEN", "").strip()
    if not admin or request.headers.get("X-SASES-Admin-Token", "") != admin:
        raise HTTPException(status_code=403, detail="admin token required")
    try:
        return tool_server_service.set_trust(server_id, body.trust_level, body.stake)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="server not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
