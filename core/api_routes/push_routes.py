"""Web Push subscription endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel
from core.auth_service import SECRET_KEY
from core.services import push_service
router = APIRouter(prefix="/push", tags=["push"])
security = HTTPBearer(auto_error=False)
def _user(c: HTTPAuthorizationCredentials | None = Depends(security)) -> int:
    if c is None: raise HTTPException(401, "Not authenticated")
    try: return int(jwt.decode(c.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError): raise HTTPException(401, "Invalid token")
class SubBody(BaseModel):
    endpoint: str
    p256dh: str = ""
    auth: str = ""
@router.post("/subscribe")
def subscribe(body: SubBody, user_id: int = Depends(_user)):
    return push_service.subscribe(user_id, body.endpoint, body.p256dh, body.auth)
@router.post("/unsubscribe")
def unsubscribe(body: SubBody, user_id: int = Depends(_user)):
    return {"ok": push_service.unsubscribe(user_id, body.endpoint)}
@router.get("/subscriptions")
def subscriptions(user_id: int = Depends(_user)):
    return {"items": push_service.list_for_user(user_id)}
