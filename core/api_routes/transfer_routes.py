"""Same-account cross-device transfer API."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..services import transfer_service

router = APIRouter(prefix="/transfer", tags=["transfer"])
security = HTTPBearer()


class TransferBody(BaseModel):
    content: str = ""
    attachments: Optional[list] = None


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"])
        return int(payload.get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


@router.get("/messages")
def list_messages(after_id: int = 0, limit: int = 100, user_id: int = Depends(get_current_user)):
    return {"messages": transfer_service.list_messages(user_id, after_id, limit)}


@router.post("/messages")
async def send_message(body: TransferBody, user_id: int = Depends(get_current_user)):
    if not str(body.content or "").strip() and not body.attachments:
        raise HTTPException(status_code=400, detail="content or attachments required")
    item = transfer_service.add_message(user_id, body.content, body.attachments)
    try:
        from .ws_routes import broadcast_to_user
        await broadcast_to_user(user_id, {"type": "transfer_message", "message": item})
    except Exception:
        pass
    return {"status": "sent", "message": item}
