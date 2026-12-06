"""Device owner grants: A controls B, owner revocable."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel

from core.auth_service import SECRET_KEY
from core.services import device_grant_service

router = APIRouter(tags=["device-grants"])
security = HTTPBearer(auto_error=False)


def _user(credentials: HTTPAuthorizationCredentials | None = Depends(security)) -> int:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


class GrantBody(BaseModel):
    grantee_user_id: int
    permissions: list[str] = ["view"]
    expires_at: str | None = None


@router.post("/devices/{device_id}/grants")
def create_grant(device_id: str, body: GrantBody, owner: int = Depends(_user)):
    try:
        return device_grant_service.grant(owner, device_id, body.grantee_user_id,
                                          body.permissions, body.expires_at)
    except PermissionError:
        raise HTTPException(403, "device not owned")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get("/devices/{device_id}/grants")
def list_grants(device_id: str, owner: int = Depends(_user)):
    items = [g for g in device_grant_service.list_for_owner(owner) if g.get("device_id") == device_id]
    return {"items": items}


@router.post("/device-grants/{grant_id}/revoke")
def revoke_grant(grant_id: int, owner: int = Depends(_user)):
    if not device_grant_service.revoke(owner, grant_id):
        raise HTTPException(404, "grant not found")
    return {"ok": True}
