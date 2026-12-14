"""Scene object and view-profile API."""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..db import db_cursor
from ..services import scene_object_service, scene_view_profile_service

router = APIRouter(prefix="/scene", tags=["scene"])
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


class VisibilityBody(BaseModel):
    field: str
    value: bool


class ProfileBody(BaseModel):
    camera: dict = {}
    layer_mode: str = "full"
    lod: str = "auto"


@router.get("/objects")
async def objects(graph_uid: str = Query(""), include_unpublished: bool = Query(False), user_id: int = Depends(_user)):
    return {"objects": scene_object_service.list_objects(_sid(user_id), graph_uid, include_unpublished=include_unpublished)}


@router.patch("/objects/{object_id}/visibility")
async def visibility(object_id: int, body: VisibilityBody, user_id: int = Depends(_user)):
    try:
        return scene_object_service.set_visibility(_sid(user_id), object_id, body.field, body.value)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="object not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/profiles/{profile}")
async def get_profile(profile: str, user_id: int = Depends(_user)):
    return scene_view_profile_service.get(_sid(user_id), profile)


@router.put("/profiles/{profile}")
async def put_profile(profile: str, body: ProfileBody, user_id: int = Depends(_user)):
    try:
        return scene_view_profile_service.put(_sid(user_id), profile, body.camera, body.layer_mode, body.lod)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
