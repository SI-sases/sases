"""Node market order API."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..db import db_cursor
from ..services import market_order_service

router = APIRouter(prefix="/market/node-orders", tags=["market"])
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
    listing_id: str


@router.post("")
async def create(body: CreateBody, user_id: int = Depends(_user)):
    try:
        return market_order_service.create_order(_sid(user_id), body.listing_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/quote")
async def quote(listing_id: str, user_id: int = Depends(_user)):
    try:
        return market_order_service.quote_listing(listing_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
async def list_orders(user_id: int = Depends(_user)):
    return {"orders": market_order_service.list_orders(_sid(user_id))}


@router.get("/entitlements")
async def entitlements(user_id: int = Depends(_user)):
    return {"entitlements": market_order_service.entitlements(_sid(user_id))}


@router.post("/{order_id}/confirm")
async def confirm(order_id: str, user_id: int = Depends(_user)):
    try:
        return market_order_service.confirm(_sid(user_id), order_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{order_id}/refund")
async def refund(order_id: str, user_id: int = Depends(_user)):
    try:
        return market_order_service.refund(_sid(user_id), order_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
