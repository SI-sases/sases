"""Credit stake HTTP routes."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..services import credit_stake_service

router = APIRouter(prefix="/credits", tags=["credits"])
security = HTTPBearer()


def _user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> int:
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


class StakeRequest(BaseModel):
    credits: float
    duration_days: int = 30


@router.post("/stake")
async def stake_credits(body: StakeRequest, user_id: int = Depends(_user)):
    try:
        return credit_stake_service.create(user_id, body.credits, body.duration_days)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/stakes")
async def list_stakes(user_id: int = Depends(_user)):
    return {"stakes": credit_stake_service.list_user(user_id)}


@router.get("/stakes/{stake_id}")
async def get_stake(stake_id: str, user_id: int = Depends(_user)):
    s = credit_stake_service.get(user_id, stake_id)
    if not s:
        raise HTTPException(status_code=404, detail="stake not found")
    return s


@router.post("/stakes/{stake_id}/release")
async def release_stake(stake_id: str, user_id: int = Depends(_user)):
    try:
        return credit_stake_service.release(user_id, stake_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="stake not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/admin/stakes/{stake_id}/slash")
async def admin_slash_stake(stake_id: str, request: Request):
    import os
    expected = os.environ.get("SASES_ADMIN_TOKEN", "").strip()
    if not expected or request.headers.get("X-SASES-Admin-Token", "") != expected:
        raise HTTPException(status_code=403, detail="admin token required")
    try:
        return credit_stake_service.slash(stake_id, "admin slash")
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="stake not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
