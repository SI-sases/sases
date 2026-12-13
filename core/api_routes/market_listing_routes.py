"""Node market listing API."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..db import db_cursor
from ..services import market_listing_service

router = APIRouter(prefix="/market/listings", tags=["market"])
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


class CreateBody(BaseModel):
    node_uid: str
    price: float = 0


@router.get("")
async def listings(user_id: int = Depends(_user)):
    return {"listings": market_listing_service.list_active()}


@router.post("")
async def create(body: CreateBody, user_id: int = Depends(_user)):
    try:
        return market_listing_service.create(_sid(user_id), body.node_uid, body.price)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{listing_id}")
async def close(listing_id: str, user_id: int = Depends(_user)):
    try:
        return market_listing_service.close(_sid(user_id), listing_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="listing not found") from exc
