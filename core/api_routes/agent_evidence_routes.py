"""Admin-only child-run evidence reports."""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..db import db_cursor
from ..services import agent_evidence_store as store
from ..services.agent_evidence import suggest_actions
from ..services import agent_experiment_service as experiments
from pydantic import BaseModel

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


class ExperimentBody(BaseModel):
    role: str
    task_type: str = "general"
    control_prompt: str = ""
    candidate_prompt: str = ""


class StopBody(BaseModel):
    experiment_id: int


@router.post("/experiments")
def create_experiment(body: ExperimentBody, user_id: int = Depends(_admin)):
    eid = experiments.create_experiment(body.role, body.task_type, body.control_prompt, body.candidate_prompt)
    return {"id": eid}


@router.get("/experiments")
def list_experiments(status: str | None = None, user_id: int = Depends(_admin)):
    return {"items": experiments.list_experiments(status=status)}


@router.get("/experiments/{experiment_id}/report")
def experiment_report(experiment_id: int, user_id: int = Depends(_admin)):
    return {"report": experiments.report(experiment_id), "verdict": experiments.verdict(experiment_id)}


@router.post("/experiments/stop")
def stop_experiment(body: StopBody, user_id: int = Depends(_admin)):
    return {"stopped": experiments.stop_experiment(body.experiment_id)}


class PromoteBody(BaseModel):
    experiment_id: int
    approved_by: str = ""


@router.post("/experiments/promote")
def promote_experiment(body: PromoteBody, user_id: int = Depends(_admin)):
    return experiments.promote(body.experiment_id, body.approved_by)


@router.post("/experiments/rollback")
def rollback_experiment(body: PromoteBody, user_id: int = Depends(_admin)):
    return experiments.rollback(body.experiment_id, body.approved_by)


class AssignBody(BaseModel):
    role: str
    task_type: str = "general"
    subject: str


@router.post("/experiments/assign")
def assign_experiment(body: AssignBody, user_id: int = Depends(_admin)):
    return experiments.assign(body.role, body.task_type, body.subject)


@router.get("/experiments/verdicts")
def experiment_verdicts(status: str = "running", user_id: int = Depends(_admin)):
    return {"items": experiments.evaluate_all(status=status)}
