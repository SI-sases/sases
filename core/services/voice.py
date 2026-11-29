"""Voice provider contracts and optional HTTP adapters.

No provider is configured by default.  When URLs are present the API can be
enabled without changing the chat pipeline.
"""
from __future__ import annotations

import base64
import json
import os
import sqlite3
import urllib.request


def _post(url: str, data: bytes, content_type: str) -> bytes:
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Content-Type": content_type,
        "Authorization": "Bearer " + os.environ.get("SASES_VOICE_API_KEY", ""),
    })
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


class ASRProvider:
    def transcribe(self, audio: bytes, lang: str = "zh") -> dict:
        raise NotImplementedError


class TTSProvider:
    def synthesize(self, text: str, voice: str = "") -> bytes:
        raise NotImplementedError


class CallProvider:
    def create_session(self, user_id: int) -> dict:
        raise NotImplementedError

    def end_session(self, session_id: str) -> None:
        raise NotImplementedError


class HTTPASRProvider(ASRProvider):
    def transcribe(self, audio: bytes, lang: str = "zh") -> dict:
        url = os.environ.get("SASES_VOICE_ASR_URL", "")
        body = _post(url, audio, "application/octet-stream")
        data = json.loads(body.decode("utf-8") or "{}")
        return {"text": str(data.get("text") or ""), "lang": lang}


class HTTPTTSProvider(TTSProvider):
    def synthesize(self, text: str, voice: str = "") -> bytes:
        url = os.environ.get("SASES_VOICE_TTS_URL", "")
        payload = json.dumps({"text": text, "voice": voice}).encode("utf-8")
        return _post(url, payload, "application/json")


class HTTPCallProvider(CallProvider):
    def create_session(self, user_id: int) -> dict:
        url = os.environ.get("SASES_VOICE_CALL_URL", "")
        payload = json.dumps({"user_id": user_id}).encode("utf-8")
        return json.loads(_post(url, payload, "application/json").decode("utf-8") or "{}")

    def end_session(self, session_id: str) -> None:
        url = os.environ.get("SASES_VOICE_CALL_URL", "")
        _post(url.rstrip("/") + "/" + session_id, b"{}", "application/json")


def enabled() -> bool:
    return os.environ.get("SASES_VOICE_ENABLED", "0") == "1" or any(
        os.environ.get(k) for k in ("SASES_VOICE_ASR_URL", "SASES_VOICE_TTS_URL", "SASES_VOICE_CALL_URL"))


def status() -> dict:
    return {
        "enabled": enabled(),
        "asr": "http" if os.environ.get("SASES_VOICE_ASR_URL") else None,
        "tts": "http" if os.environ.get("SASES_VOICE_TTS_URL") else None,
        "call": "http" if os.environ.get("SASES_VOICE_CALL_URL") else None,
        "store_audio": os.environ.get("SASES_VOICE_STORE_AUDIO", "0") == "1",
    }


def asr_provider() -> ASRProvider | None:
    return HTTPASRProvider() if os.environ.get("SASES_VOICE_ASR_URL") else None


def tts_provider() -> TTSProvider | None:
    return HTTPTTSProvider() if os.environ.get("SASES_VOICE_TTS_URL") else None


def call_provider() -> CallProvider | None:
    return HTTPCallProvider() if os.environ.get("SASES_VOICE_CALL_URL") else None


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS voice_sessions ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, conversation_id INTEGER, "
        "mode TEXT, provider TEXT, status TEXT, started_at INTEGER, ended_at INTEGER)"
    )
    conn.commit()
