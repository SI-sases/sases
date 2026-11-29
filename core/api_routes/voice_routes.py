"""Voice API placeholders.

Disabled by default.  Providers are wired later through core.services.voice.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..db import db_cursor
from ..services import voice
from .auth_routes import get_current_user

router = APIRouter(prefix="/voice", tags=["voice"])


@router.get("/status")
async def voice_status(user_id: int = Depends(get_current_user)):
    with db_cursor(commit=True) as cur:
        voice.ensure_schema(cur.connection)
    return voice.status()


@router.post("/transcribe")
async def transcribe(user_id: int = Depends(get_current_user)):
    if not voice.enabled():
        raise HTTPException(status_code=501, detail="voice disabled")
    raise HTTPException(status_code=501, detail="ASR provider not configured")


@router.post("/synthesize")
async def synthesize(user_id: int = Depends(get_current_user)):
    if not voice.enabled():
        raise HTTPException(status_code=501, detail="voice disabled")
    raise HTTPException(status_code=501, detail="TTS provider not configured")


@router.post("/call/token")
async def call_token(user_id: int = Depends(get_current_user)):
    if not voice.enabled():
        raise HTTPException(status_code=501, detail="voice disabled")
    raise HTTPException(status_code=501, detail="call provider not configured")
