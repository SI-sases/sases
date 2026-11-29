"""Voice API.

Disabled by default.  Configure SASES_VOICE_*_URL to enable a provider.
"""
from __future__ import annotations

import base64

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..db import db_cursor
from ..services import voice
from .auth_routes import get_current_user

router = APIRouter(prefix="/voice", tags=["voice"])


class TranscribeBody(BaseModel):
    audio_base64: str
    lang: str = "zh"


class SynthesizeBody(BaseModel):
    text: str
    voice: str = ""


class CallBody(BaseModel):
    conversation_id: int = 0


@router.get("/status")
async def voice_status(user_id: int = Depends(get_current_user)):
    with db_cursor(commit=True) as cur:
        voice.ensure_schema(cur.connection)
    return voice.status()


@router.post("/transcribe")
async def transcribe(body: TranscribeBody, user_id: int = Depends(get_current_user)):
    provider = voice.asr_provider()
    if not voice.enabled() or not provider:
        raise HTTPException(status_code=501, detail="ASR provider not configured")
    try:
        audio = base64.b64decode(body.audio_base64)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid audio")
    try:
        return provider.transcribe(audio, body.lang)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"ASR failed: {exc}")


@router.post("/synthesize")
async def synthesize(body: SynthesizeBody, user_id: int = Depends(get_current_user)):
    provider = voice.tts_provider()
    if not voice.enabled() or not provider:
        raise HTTPException(status_code=501, detail="TTS provider not configured")
    try:
        audio = provider.synthesize(body.text, body.voice)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"TTS failed: {exc}")
    return {"audio_base64": base64.b64encode(audio).decode("ascii")}


@router.post("/call/token")
async def call_token(body: CallBody, user_id: int = Depends(get_current_user)):
    provider = voice.call_provider()
    if not voice.enabled() or not provider:
        raise HTTPException(status_code=501, detail="call provider not configured")
    try:
        return provider.create_session(int(user_id))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"call failed: {exc}")
