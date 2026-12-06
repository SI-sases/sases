"""A/B control command API."""
from __future__ import annotations
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel
from core.auth_service import SECRET_KEY
from core.api_routes.node_routes import _manifest_node
from core.services import control_service

router = APIRouter(prefix="/control", tags=["control"])
security = HTTPBearer(auto_error=False)

def _user(credentials: HTTPAuthorizationCredentials | None = Depends(security)) -> int:
    if credentials is None: raise HTTPException(401, "Not authenticated")
    try: return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError): raise HTTPException(401, "Invalid token")

class SendBody(BaseModel):
    device_id: str
    action: str
    payload: dict | None = None
    grant_id: int | None = None
    nonce: str | None = None

class NodeBody(BaseModel):
    node_id: str

class ResultBody(BaseModel):
    id: str
    status: str
    result: dict | None = None

@router.post("/send")
def send(body: SendBody, user_id: int = Depends(_user)):
    try:
        return control_service.send(user_id, body.device_id, body.action, body.payload, body.grant_id, body.nonce)
    except PermissionError:
        raise HTTPException(403, "control not granted")
    except ValueError as exc:
        raise HTTPException(400, str(exc))

@router.get("/commands/{command_id}")
def get_command(command_id: str, user_id: int = Depends(_user)):
    item = control_service.get(command_id)
    if not item or int(item.get("from_user_id") or 0) != int(user_id):
        raise HTTPException(404, "command not found")
    return item

@router.post("/commands/{command_id}/cancel")
def cancel(command_id: str, user_id: int = Depends(_user)):
    if not control_service.cancel(command_id, user_id):
        raise HTTPException(404, "command not found")
    return {"ok": True}

@router.post("/claim")
def claim(body: NodeBody, x_sases_node_manifest: str | None = Header(default=None, alias="X-SASES-Node-Manifest")):
    payload, node = _manifest_node(x_sases_node_manifest)
    if body.node_id != payload.get("node_id") or body.node_id != node.get("node_id"):
        raise HTTPException(403, "node mismatch")
    return {"command": control_service.claim(body.node_id)}

@router.post("/result")
def result(body: ResultBody, x_sases_node_manifest: str | None = Header(default=None, alias="X-SASES-Node-Manifest")):
    payload, node = _manifest_node(x_sases_node_manifest)
    item = control_service.get(body.id)
    if not item or item.get("device_id") != node.get("node_id"):
        raise HTTPException(404, "command not found")
    try:
        if not control_service.result(body.id, body.status, body.result):
            raise HTTPException(409, "command not leased")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"ok": True}
