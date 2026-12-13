"""Plugin registry API."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from ..auth_service import SECRET_KEY
from ..services import plugin_registry_service

router = APIRouter(prefix="/plugins", tags=["plugins"])
security = HTTPBearer()


def _user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> int:
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


@router.get("")
async def plugins(user_id: int = Depends(_user)):
    return {"plugins": plugin_registry_service.list_plugins()}
