"""Node kind policy API."""
import os
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..services import node_kind_service

router = APIRouter(prefix="/node-kinds", tags=["node-kinds"])
security = HTTPBearer()


def _user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> int:
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


class PolicyBody(BaseModel):
    name: str
    enabled: bool | None = None
    requires_stake: bool | None = None


@router.get("")
async def kinds(user_id: int = Depends(_user)):
    return {"kinds": node_kind_service.list_kinds()}


@router.post("/policy")
async def policy(body: PolicyBody, request: Request, user_id: int = Depends(_user)):
    admin = os.environ.get("SASES_ADMIN_TOKEN", "").strip()
    if not admin or request.headers.get("X-SASES-Admin-Token", "") != admin:
        raise HTTPException(status_code=403, detail="admin token required")
    try:
        return node_kind_service.set_policy(body.name, body.enabled, body.requires_stake)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
