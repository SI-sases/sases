# core/api_routes/upload_routes.py
import os
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..services import upload_service
from ..db import db_cursor

router = APIRouter(prefix="/upload", tags=["upload"])
security = HTTPBearer()


class UploadBody(BaseModel):
    original_name: str
    base64_data: str


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = int(payload.get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")
    return user_id


@router.post("/image")
async def upload_image(body: UploadBody, user_id: int = Depends(get_current_user)):
    result = upload_service.upload_base64(user_id, body.original_name, body.base64_data)
    if not result.get('success'):
        raise HTTPException(status_code=400, detail=result.get('error', 'upload failed'))
    return result


@router.post("/file")
async def upload_file(body: UploadBody, user_id: int = Depends(get_current_user)):
    result = upload_service.upload_base64(user_id, body.original_name, body.base64_data)
    if not result.get('success'):
        raise HTTPException(status_code=400, detail=result.get('error', 'upload failed'))
    return result

@router.get("/attachments/{file_id}")
async def download_attachment(file_id: str, user_id: int = Depends(get_current_user)):
    item = upload_service.get_attachment(file_id)
    if not item or int(item.get("user_id") or 0) != int(user_id):
        raise HTTPException(status_code=404, detail="attachment not found")
    path = os.path.join(upload_service.UPLOAD_DIR, str(item.get("stored_path") or ""))
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="file missing")
    return FileResponse(path, media_type=item.get("mime_type") or "application/octet-stream",
                        filename=item.get("original_name") or file_id)


@router.delete("/attachments/{file_id}")
async def delete_attachment(file_id: str, user_id: int = Depends(get_current_user)):
    item = upload_service.get_attachment(file_id)
    if not item or int(item.get("user_id") or 0) != int(user_id):
        raise HTTPException(status_code=404, detail="attachment not found")
    path = os.path.join(upload_service.UPLOAD_DIR, str(item.get("stored_path") or ""))
    try:
        if os.path.isfile(path):
            os.remove(path)
    except Exception:
        pass
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM attachments WHERE file_id=? AND user_id=?", (file_id, int(user_id)))
    return {"ok": True}
