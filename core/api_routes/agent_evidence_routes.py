"""Admin-only child-run evidence reports."""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..db import db_cursor
from ..services import agent_evidence_store as store
from ..services.agent_evidence import suggest_actions

router = APIRouter(prefix="/agent", tags=["agent-evidence"])
security = HTTPBearer()


def _user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"])
        return int(payload.get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


def _admin(user_id: int = Depends(_user)):
    with db_cursor() as cur:
        cur.execute("SELECT is_admin FROM users WHERE id=?", (int(user_id),))
        row = cur.fetchone()
    if not row or not int(row["is_admin"] if isinstance(row, dict) else row[0] or 0):
        raise HTTPException(status_code=403, detail="admin required")
    return user_id


@router.get("/evidence")
def list_evidence(role: str | None = None, task_type: str | None = None,
                  limit: int = Query(100, ge=1, le=500), user_id: int = Depends(_admin)):
    return {"items": store.list_evidence(role=role, task_type=task_type, limit=limit)}


@router.get("/evidence/report")
def report(role: str | None = None, task_type: str | None = None,
           limit: int = Query(2000, ge=1, le=5000), user_id: int = Depends(_admin)):
    return {"report": store.report(role=role, task_type=task_type, limit=limit)}


@router.get("/evidence/suggestions")
def suggestions(role: str | None = None, task_type: str | None = None,
                user_id: int = Depends(_admin)):
    groups = store.report(role=role, task_type=task_type)
    return {"suggestions": [{"group": g, "actions": suggest_actions(g)} for g in groups]}
