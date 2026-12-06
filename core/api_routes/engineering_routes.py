"""Engineering run/evidence API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel

from core.auth_service import SECRET_KEY
from core.services import engineering_service

router = APIRouter(prefix="/engineering", tags=["engineering"])
security = HTTPBearer(auto_error=False)


def _user(credentials: HTTPAuthorizationCredentials | None = Depends(security)) -> int:
    if credentials is None:
        raise HTTPException(401, "Not authenticated")
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(401, "Invalid token")


class RunBody(BaseModel):
    goal: str
    target: str = "desktop"
    contract: dict | None = None
    max_attempts: int = 2


class StepBody(BaseModel):
    name: str
    status: str = "running"
    command: str = ""
    exit_code: int | None = None
    stdout_path: str = ""
    stderr_path: str = ""
    evidence: dict | None = None


class EvidenceBody(BaseModel):
    kind: str
    path: str = ""
    sha256: str = ""
    meta: dict | None = None


class FinishBody(BaseModel):
    status: str
    failure_type: str = ""
    reason: str = ""


@router.get("/capabilities")
def capabilities(user: int = Depends(_user)):
    return engineering_service.capabilities()


@router.post("/runs")
def create_run(body: RunBody, user: int = Depends(_user)):
    return {"run_id": engineering_service.create_run(body.goal, body.target, body.contract, body.max_attempts)}


@router.get("/runs/{run_id}")
def get_run(run_id: str, user: int = Depends(_user)):
    item = engineering_service.get_run(run_id)
    if not item:
        raise HTTPException(404, "run not found")
    return item


@router.post("/runs/{run_id}/step")
def add_step(run_id: str, body: StepBody, user: int = Depends(_user)):
    return {"step_id": engineering_service.add_step(run_id, body.name, body.status, body.command,
                                                    body.exit_code, body.stdout_path, body.stderr_path, body.evidence)}


@router.post("/runs/{run_id}/evidence")
def add_evidence(run_id: str, body: EvidenceBody, user: int = Depends(_user)):
    engineering_service.add_evidence(run_id, body.kind, body.path, body.sha256, body.meta)
    return {"ok": True}


@router.post("/runs/{run_id}/finish")
def finish(run_id: str, body: FinishBody, user: int = Depends(_user)):
    return engineering_service.finish(run_id, body.status, body.failure_type, body.reason)
