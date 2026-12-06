from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .auth_routes import get_current_user
from ..services import personality_service

router = APIRouter(prefix="/user", tags=["personality"])


class PersonalityBody(BaseModel):
    mode: str
    custom: str = ""
    avatar: str = ""


@router.get("/personality")
async def get_personality(user=Depends(get_current_user)):
    state = personality_service.get(user["id"])
    state["options"] = personality_service.options()
    return state


@router.put("/personality")
async def put_personality(body: PersonalityBody, user=Depends(get_current_user)):
    try:
        state = personality_service.set(user["id"], body.mode, body.custom, body.avatar)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    state["options"] = personality_service.options()
    return state
