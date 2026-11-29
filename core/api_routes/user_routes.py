# -*- coding: utf-8 -*-
"""用户公开信息路由"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional
from ..db import db_cursor
from .auth_routes import get_current_user
import base64
import hashlib
import json
import io
import os
from pathlib import Path as _Path

router = APIRouter(tags=["user"])

class UpdateProfileRequest(BaseModel):
    nickname: Optional[str] = None
    gender: Optional[str] = None
    region: Optional[str] = None
    signature: Optional[str] = None

@router.get("/u/{sases_id}")
async def get_user_card(sases_id: str):
    """公开名片页：根据 sases_id 返回用户名、handle、display_name。"""
    with db_cursor() as cur:
        cur.execute(
            "SELECT u.sases_id, u.handle, u.display_name, "
            "(SELECT url FROM user_avatars a WHERE a.user_id=u.id) AS avatar_url "
            "FROM users u WHERE u.sases_id = ?",
            (sases_id,),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="用户不存在")
    return {
        "sases_id": row["sases_id"],
        "handle": row["handle"],
        "display_name": row["display_name"],
        "avatar_url": row["avatar_url"] or "",
    }

@router.get("/user/profile")
async def get_user_profile(user_info = Depends(get_current_user)):
    # 兼容 get_current_user 返回字典或直接返回 ID 的情况
    _uid = user_info.get('id', user_info.get('user_id')) if isinstance(user_info, dict) else user_info
    with db_cursor() as cur:
        cur.execute("SELECT id, username, sases_id, handle, display_name, gender, region, signature, credits FROM users WHERE id=?", (_uid,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="用户不存在")
        data = dict(row)
        try:
            cur.execute("CREATE TABLE IF NOT EXISTS user_avatars (user_id INTEGER PRIMARY KEY, url TEXT, hash TEXT, updated_at TEXT)")
            cur.execute("SELECT url FROM user_avatars WHERE user_id=?", (_uid,))
            av = cur.fetchone()
            data["avatar_url"] = av["url"] if av else ""
            cur.execute("CREATE TABLE IF NOT EXISTS user_ai_avatars (user_id INTEGER PRIMARY KEY, url TEXT, hash TEXT, updated_at TEXT)")
            cur.execute("SELECT url FROM user_ai_avatars WHERE user_id=?", (_uid,))
            aiv = cur.fetchone()
            data["ai_avatar_url"] = aiv["url"] if aiv else ""
        except Exception:
            data["avatar_url"] = ""
            data["ai_avatar_url"] = ""
        return data

@router.put("/user/profile")
async def update_user_profile(body: UpdateProfileRequest, user_info = Depends(get_current_user)):
    _uid = user_info.get('id', user_info.get('user_id')) if isinstance(user_info, dict) else user_info
    with db_cursor(commit=True) as cur:
        if body.nickname is not None:
            cur.execute("UPDATE users SET display_name=? WHERE id=?", (body.nickname, _uid))
            # 同步更新历史会话的标题
            cur.execute("UPDATE conversations SET title=? WHERE target_user_id=? AND is_friend_chat=1", (body.nickname, _uid))
        if body.gender is not None:
            cur.execute("UPDATE users SET gender=? WHERE id=?", (body.gender, _uid))
        if body.region is not None:
            cur.execute("UPDATE users SET region=? WHERE id=?", (body.region, _uid))
        if body.signature is not None:
            cur.execute("UPDATE users SET signature=? WHERE id=?", (body.signature, _uid))
    return {"status": "updated"}




def _avatar_daily_limit() -> int:
    try:
        return max(0, int(os.environ.get("SASES_AVATAR_DAILY_LIMIT", "10")))
    except ValueError:
        return 10


def _avatar_rate_ok(uid: int) -> bool:
    limit = _avatar_daily_limit()
    if limit <= 0:
        return True
    with db_cursor(commit=True) as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS avatar_upload_events (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, created_at INTEGER)")
        cur.execute("SELECT COUNT(*) FROM avatar_upload_events WHERE user_id=? AND created_at>strftime('%s','now')-86400", (uid,))
        used = int(cur.fetchone()[0])
        if used >= limit:
            return False
        cur.execute("INSERT INTO avatar_upload_events(user_id,created_at) VALUES(?,strftime('%s','now'))", (uid,))
    return True


def _moderate_avatar(image, raw: bytes, uid: int = 0) -> None:
    from urllib.request import Request, urlopen
    if image.width < 64 or image.height < 64:
        raise HTTPException(status_code=400, detail="avatar too small")
    mode = os.environ.get("SASES_AVATAR_MODERATION", "local").strip().lower()
    if mode == "none":
        return
    if mode == "local":
        from ..services import avatar_moderation
        try:
            threshold = None
            if uid:
                with db_cursor() as cur:
                    threshold = avatar_moderation.user_threshold(cur, uid)
            result = avatar_moderation.check(raw, threshold)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"avatar moderation unavailable: {exc}")
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=f"avatar rejected by moderation ({result.get('label')})")
        return
    endpoint = os.environ.get("SASES_AVATAR_MODERATION_URL", "").strip()
    if not endpoint:
        return
    try:
        req = Request(endpoint, data=raw, method="POST",
                      headers={"Content-Type": "application/octet-stream"})
        with urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
        if not payload.get("ok"):
            raise HTTPException(status_code=400, detail="avatar rejected by moderation")
    except HTTPException:
        raise
    except Exception:
        # fail closed when a moderation service is configured but unavailable
        raise HTTPException(status_code=503, detail="avatar moderation unavailable")


def _remember_avatar(cur, uid: int, kind: str, old_url: str, new_url: str) -> None:
    cur.execute("CREATE TABLE IF NOT EXISTS avatar_history (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT, url TEXT, created_at TEXT)")
    if old_url:
        cur.execute("INSERT INTO avatar_history(user_id,kind,url,created_at) VALUES(?,?,?,datetime('now'))",
                    (uid, kind, old_url))


class AvatarBody(BaseModel):
    original_name: str = "avatar.jpg"
    base64_data: str


@router.post("/user/avatar")
async def upload_avatar(body: AvatarBody, user_info=Depends(get_current_user)):
    from PIL import Image
    _uid = user_info.get("id", user_info.get("user_id")) if isinstance(user_info, dict) else user_info
    if not _avatar_rate_ok(_uid):
        raise HTTPException(status_code=429, detail="avatar daily limit reached")
    try:
        raw = base64.b64decode(body.base64_data)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid base64")
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="avatar too large")
    try:
        image = Image.open(io.BytesIO(raw)).convert("RGB")
        _moderate_avatar(image, raw, _uid)
        image.thumbnail((512, 512))
        digest = hashlib.sha256(raw).hexdigest()[:16]
        out_dir = _Path("uploads") / "avatars"
        out_dir.mkdir(parents=True, exist_ok=True)
        name = f"u{_uid}_{digest}.jpg"
        image.save(out_dir / name, "JPEG", quality=88, optimize=True)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid image")
    url = f"/uploads/avatars/{name}?v={digest}"
    with db_cursor(commit=True) as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS user_avatars (user_id INTEGER PRIMARY KEY, url TEXT, hash TEXT, updated_at TEXT)")
        cur.execute("SELECT url FROM user_avatars WHERE user_id=?", (_uid,))
        old = cur.fetchone()
        _remember_avatar(cur, _uid, "user", old["url"] if old else "", url)
        cur.execute("INSERT INTO user_avatars(user_id,url,hash,updated_at) VALUES(?,?,?,datetime('now')) "
                    "ON CONFLICT(user_id) DO UPDATE SET url=excluded.url,hash=excluded.hash,updated_at=excluded.updated_at",
                    (_uid, url, digest))
    return {"status": "updated", "avatar_url": url, "hash": digest}


@router.post("/user/ai-avatar")
async def upload_ai_avatar(body: AvatarBody, user_info=Depends(get_current_user)):
    from PIL import Image
    _uid = user_info.get("id", user_info.get("user_id")) if isinstance(user_info, dict) else user_info
    if not _avatar_rate_ok(_uid):
        raise HTTPException(status_code=429, detail="avatar daily limit reached")
    try:
        raw = base64.b64decode(body.base64_data)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid base64")
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="avatar too large")
    try:
        image = Image.open(io.BytesIO(raw)).convert("RGB")
        _moderate_avatar(image, raw, _uid)
        image.thumbnail((512, 512))
        digest = hashlib.sha256(raw).hexdigest()[:16]
        out_dir = _Path("uploads") / "avatars"
        out_dir.mkdir(parents=True, exist_ok=True)
        name = f"ai{_uid}_{digest}.jpg"
        image.save(out_dir / name, "JPEG", quality=88, optimize=True)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid image")
    url = f"/uploads/avatars/{name}?v={digest}"
    with db_cursor(commit=True) as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS user_ai_avatars (user_id INTEGER PRIMARY KEY, url TEXT, hash TEXT, updated_at TEXT)")
        cur.execute("SELECT url FROM user_ai_avatars WHERE user_id=?", (_uid,))
        old = cur.fetchone()
        _remember_avatar(cur, _uid, "ai", old["url"] if old else "", url)
        cur.execute("INSERT INTO user_ai_avatars(user_id,url,hash,updated_at) VALUES(?,?,?,datetime('now')) "
                    "ON CONFLICT(user_id) DO UPDATE SET url=excluded.url,hash=excluded.hash,updated_at=excluded.updated_at",
                    (_uid, url, digest))
    return {"status": "updated", "avatar_url": url, "hash": digest}


@router.get("/user/avatar/history")
async def avatar_history(user_info=Depends(get_current_user)):
    _uid = user_info.get("id", user_info.get("user_id")) if isinstance(user_info, dict) else user_info
    with db_cursor() as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS avatar_history (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT, url TEXT, created_at TEXT)")
        cur.execute("SELECT kind,url,created_at FROM avatar_history WHERE user_id=? ORDER BY id DESC LIMIT 20",
                    (_uid,))
        rows = cur.fetchall()
    return {"history": [dict(r) for r in rows]}


@router.get("/user/avatar/moderation")
async def get_avatar_moderation(user_info=Depends(get_current_user)):
    from ..services import avatar_moderation
    _uid = user_info.get("id", user_info.get("user_id")) if isinstance(user_info, dict) else user_info
    with db_cursor() as cur:
        threshold = avatar_moderation.user_threshold(cur, _uid)
    return {"threshold": threshold, "status": avatar_moderation.status()}


class ModerationBody(BaseModel):
    threshold: float


@router.put("/user/avatar/moderation")
async def set_avatar_moderation(body: ModerationBody, user_info=Depends(get_current_user)):
    from ..services import avatar_moderation
    _uid = user_info.get("id", user_info.get("user_id")) if isinstance(user_info, dict) else user_info
    with db_cursor(commit=True) as cur:
        threshold = avatar_moderation.set_user_threshold(cur, _uid, body.threshold)
    return {"ok": True, "threshold": threshold}
