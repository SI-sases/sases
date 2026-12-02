# core/api_routes/scheduled_routes.py
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..services import scheduled_task_service

router = APIRouter(prefix="/scheduled", tags=["scheduled"])
security = HTTPBearer()


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = int(payload.get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")
    return user_id


class CreateTaskRequest(BaseModel):
    name: str
    cron_expr: str
    task_template: str
    conversation_id: int
    supervisor_id: str
    timezone: Optional[str] = "Asia/Shanghai"
    capsule_snapshot: Optional[dict] = None
    one_time_at: Optional[str] = None
    target_type: Optional[str] = "conversation"
    target_config: Optional[dict] = None
    target_confirmed: Optional[bool] = False
    rrule: Optional[str] = None


class UpdateTaskRequest(BaseModel):
    name: Optional[str] = None
    task_template: Optional[str] = None
    cron_expr: Optional[str] = None
    target_type: Optional[str] = None
    target_config: Optional[dict] = None


class ToggleTaskRequest(BaseModel):
    enabled: bool


@router.post("/create")
async def create_task(body: CreateTaskRequest, user_id: int = Depends(get_current_user)):
    if (body.target_type or "conversation") == "desktop_window" and not body.target_confirmed:
        raise HTTPException(status_code=428, detail="desktop target requires confirmation")
    try:
        task_id = scheduled_task_service.create_task(
            user_id=user_id,
            name=body.name,
            cron_expr=body.cron_expr,
            task_template=body.task_template,
            conversation_id=body.conversation_id,
            supervisor_id=body.supervisor_id,
            timezone=body.timezone or "Asia/Shanghai",
            capsule_snapshot=body.capsule_snapshot,
            one_time_at=body.one_time_at,
            target_type=body.target_type or "conversation",
            target_config=body.target_config,
            rrule=body.rrule,
        )
        return {"ok": True, "task_id": task_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/windows")
async def list_windows(user_id: int = Depends(get_current_user)):
    try:
        from ..services import schedule_targets
        return {"ok": True, "windows": schedule_targets.list_windows()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/runs/{run_id}/artifact")
async def run_artifact(run_id: int, user_id: int = Depends(get_current_user)):
    from ..db import db_cursor
    import json as _json
    from pathlib import Path as _Path
    with db_cursor() as cur:
        cur.execute("SELECT result_json FROM scheduled_task_runs WHERE id=? AND user_id=?",
                    (run_id, user_id))
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="run not found")
    try:
        data = _json.loads(row["result_json"] or "{}")
    except Exception:
        data = {}
    target = data.get("target_result") or {}
    path = str(target.get("screenshot") or data.get("screenshot") or "")
    if not path:
        raise HTTPException(status_code=404, detail="artifact not found")
    resolved = _Path(path).resolve()
    allowed = (_Path("D:/SASES-Tasks").resolve(), _Path("data").resolve())
    if not any(str(resolved).startswith(str(base)) for base in allowed):
        raise HTTPException(status_code=403, detail="artifact outside allowed root")
    if not resolved.is_file():
        raise HTTPException(status_code=404, detail="artifact file missing")
    return FileResponse(str(resolved))


@router.get("/{task_id}/runs")
async def task_runs(task_id: str, user_id: int = Depends(get_current_user)):
    task = scheduled_task_service.get_task(task_id, user_id)
    if not task:
        raise HTTPException(status_code=404, detail="task not found")
    return {"ok": True, "runs": scheduled_task_service.list_runs(task_id, user_id)}


@router.post("/{task_id}/run-now")
async def run_now(task_id: str, user_id: int = Depends(get_current_user)):
    task = scheduled_task_service.get_task(task_id, user_id)
    if not task:
        raise HTTPException(status_code=404, detail="task not found")
    result = await scheduled_task_service.execute_task(task)
    return {"ok": bool(result.get("ok")), "result": result}


@router.patch("/{task_id}")
async def update_task(task_id: str, body: UpdateTaskRequest,
                      user_id: int = Depends(get_current_user)):
    ok = scheduled_task_service.update_task(
        task_id, user_id, name=body.name, task_template=body.task_template,
        cron_expr=body.cron_expr, target_type=body.target_type,
        target_config=body.target_config)
    if not ok:
        raise HTTPException(status_code=404, detail="task not found")
    return {"ok": True}


@router.get("/list")
async def list_tasks(user_id: int = Depends(get_current_user)):
    try:
        tasks = scheduled_task_service.list_tasks(user_id)
        return {"ok": True, "tasks": tasks}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@router.get("/debug/{task_id}")
async def debug_task(task_id: str, user_id: int = Depends(get_current_user)):
    """Read-only diagnosis: which DB/cwd does the API see for this task?"""
    import os
    from ..db import DB_PATH, db_cursor
    with db_cursor() as cur:
        cur.execute("SELECT t.*, (SELECT status FROM scheduled_task_runs r WHERE r.task_id=t.id ORDER BY r.id DESC LIMIT 1) AS last_run_status FROM scheduled_tasks t WHERE t.id=?", (task_id,))
        row = cur.fetchone()
    return {
        "cwd": os.getcwd(),
        "db_path": DB_PATH,
        "task_id": task_id,
        "api_user_id": user_id,
        "db_row": dict(row) if row else None,
    }

@router.get("/{task_id}")
async def get_task(task_id: str, user_id: int = Depends(get_current_user)):
    task = scheduled_task_service.get_task(task_id, user_id)
    if not task:
        raise HTTPException(status_code=404, detail="task not found")
    return {"ok": True, "task": task}


@router.patch("/{task_id}/toggle")
async def toggle_task(task_id: str, body: ToggleTaskRequest, user_id: int = Depends(get_current_user)):
    ok = scheduled_task_service.toggle_task(task_id, user_id, body.enabled)
    if not ok:
        raise HTTPException(status_code=404, detail="task not found")
    return {"ok": True}


@router.delete("/{task_id}")
async def delete_task(task_id: str, user_id: int = Depends(get_current_user)):
    ok = scheduled_task_service.delete_task(task_id, user_id)
    if not ok:
        raise HTTPException(status_code=404, detail="task not found")
    return {"ok": True}