"""Node trust registry API."""
import os
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..services import node_trust_service

router = APIRouter(prefix="/node-trust", tags=["node-trust"])
security = HTTPBearer()


def _user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> int:
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


class RegisterBody(BaseModel):
    node_id: str
    public_key: str = ""
    url: str = ""
    role: str = "observer"
    capabilities: list = []


@router.get("/nodes")
async def nodes(role: str = "", trust_level: str = "", user_id: int = Depends(_user)):
    return {"nodes": node_trust_service.list_nodes(role, trust_level)}


@router.get("/nodes/{node_id}")
async def node(node_id: str, user_id: int = Depends(_user)):
    n = node_trust_service.get(node_id)
    if not n:
        raise HTTPException(status_code=404, detail="node not found")
    return n


@router.post("/register")
async def register(body: RegisterBody, request: Request, user_id: int = Depends(_user)):
    role = body.role if body.role in ("observer", "small_hub") else "observer"
    admin = os.environ.get("SASES_ADMIN_TOKEN", "").strip()
    is_admin = bool(admin) and request.headers.get("X-SASES-Admin-Token", "") == admin
    try:
        return node_trust_service.upsert(body.node_id, body.public_key, body.url, body.role if is_admin else role,
                                         "trusted" if is_admin else "probation", 0, body.capabilities)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
