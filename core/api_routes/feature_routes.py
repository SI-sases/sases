"""Feature flag API."""
import os
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..services import feature_flag_service, cdk_service

router = APIRouter(prefix="/features", tags=["features"])
security = HTTPBearer()


def _user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> int:
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


class FlagBody(BaseModel):
    name: str
    enabled: bool


class CdkCreateBody(BaseModel):
    feature: str
    max_uses: int = 1
    days: int = 30


class CdkRedeemBody(BaseModel):
    code: str


@router.get("")
async def flags(user_id: int = Depends(_user)):
    merged = dict(feature_flag_service.all_flags())
    merged.update(cdk_service.user_flags(user_id))
    return {"flags": merged, "enforce": feature_flag_service.cdk_enforced()}


@router.post("/cdk/create")
async def create_cdk(body: CdkCreateBody, request: Request):
    admin = os.environ.get("SASES_ADMIN_TOKEN", "").strip()
    if not admin or request.headers.get("X-SASES-Admin-Token", "") != admin:
        raise HTTPException(status_code=403, detail="admin token required")
    try:
        return cdk_service.create_code(body.feature, body.max_uses, body.days)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/cdk/redeem")
async def redeem_cdk(body: CdkRedeemBody, user_id: int = Depends(_user)):
    try:
        return cdk_service.redeem(user_id, body.code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/set")
async def set_flag(body: FlagBody, request: Request):
    admin = os.environ.get("SASES_ADMIN_TOKEN", "").strip()
    if not admin or request.headers.get("X-SASES-Admin-Token", "") != admin:
        raise HTTPException(status_code=403, detail="admin token required")
    try:
        return {"flags": feature_flag_service.set_flag(body.name, body.enabled)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
