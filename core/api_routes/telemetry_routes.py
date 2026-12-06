"""Read-only telemetry API."""
from fastapi import APIRouter, Depends, HTTPException, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel
from core.auth_service import SECRET_KEY
from core.services import telemetry_service
from core.api_routes.node_routes import _manifest_node

router = APIRouter(prefix="/telemetry", tags=["telemetry"])
security = HTTPBearer(auto_error=False)

def _user(c: HTTPAuthorizationCredentials | None = Depends(security)) -> int:
    if c is None: raise HTTPException(401, "Not authenticated")
    try: return int(jwt.decode(c.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError): raise HTTPException(401, "Invalid token")

class EventBody(BaseModel):
    event_type: str
    device_id: str = ""
    severity: str = "info"
    payload: dict | None = None

@router.post("/events")
def add_event(body: EventBody, user_id: int = Depends(_user)):
    try:
        return {"id": telemetry_service.record(user_id, body.device_id, body.event_type, body.severity, body.payload)}
    except ValueError as exc:
        raise HTTPException(400, str(exc))

@router.get("/events")
def list_events(device_id: str | None = None, limit: int = 50, user_id: int = Depends(_user)):
    return {"events": telemetry_service.list_events(user_id, device_id, limit)}


@router.post("/agent-event")
def agent_event(body: EventBody, x_sases_node_manifest: str | None = Header(default=None, alias="X-SASES-Node-Manifest")):
    payload, node = _manifest_node(x_sases_node_manifest)
    try:
        return {"id": telemetry_service.record(int(node["user_id"]), body.device_id or node.get("node_id", ""),
                                               body.event_type, body.severity, body.payload)}
    except ValueError as exc:
        raise HTTPException(400, str(exc))
