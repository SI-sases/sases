"""Voice provider contracts.

This module intentionally contains no ASR/TTS/call implementation.  Providers
are plugged in later; the API stays disabled until then.
"""
from __future__ import annotations

import os
import sqlite3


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


def enabled() -> bool:
    return os.environ.get("SASES_VOICE_ENABLED", "0") == "1"


def status() -> dict:
    return {
        "enabled": enabled(),
        "asr": os.environ.get("SASES_VOICE_ASR_PROVIDER", "") or None,
        "tts": os.environ.get("SASES_VOICE_TTS_PROVIDER", "") or None,
        "call": os.environ.get("SASES_VOICE_CALL_PROVIDER", "") or None,
        "store_audio": os.environ.get("SASES_VOICE_STORE_AUDIO", "0") == "1",
    }


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS voice_sessions ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, conversation_id INTEGER, "
        "mode TEXT, provider TEXT, status TEXT, started_at INTEGER, ended_at INTEGER)"
    )
    conn.commit()
