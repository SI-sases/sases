"""Read-only root/child run state for the chat UI."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from ..auth_service import SECRET_KEY
from ..db import db_cursor
from ..services import agent_runtime

router = APIRouter(prefix="/agent-runtime", tags=["agent-runtime"])
security = HTTPBearer()


def _user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> int:
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


@router.get("/runs/{run_id}")
def get_run(run_id: int, user_id: int = Depends(_user)):
    run = agent_runtime.get(run_id)
    if not run or int(run.get("user_id") or 0) != int(user_id):
        raise HTTPException(status_code=404, detail="run not found")
    return {k: run.get(k) for k in ("id", "parent_run_id", "root_run_id", "role", "depth", "status", "result")}


@router.get("/runs/{run_id}/children")
def children(run_id: int, user_id: int = Depends(_user)):
    run = agent_runtime.get(run_id)
    if not run or int(run.get("user_id") or 0) != int(user_id):
        raise HTTPException(status_code=404, detail="run not found")
    with db_cursor() as cur:
        cur.execute("SELECT id,status,role,depth,goal,result FROM supervisor_runs WHERE parent_run_id=? ORDER BY id", (int(run_id),))
        return {"children": [dict(r) for r in cur.fetchall()]}


@router.post("/runs/{run_id}/cancel")
def cancel(run_id: int, user_id: int = Depends(_user)):
    run = agent_runtime.get(run_id)
    if not run or int(run.get("user_id") or 0) != int(user_id):
        raise HTTPException(status_code=404, detail="run not found")
    agent_runtime.cancel(run_id, user_id)
    return {"ok": True}


@router.get("/conversations/{conversation_id}/children")
def conversation_children(conversation_id: int, user_id: int = Depends(_user)):
    with db_cursor() as cur:
        cur.execute("SELECT user_id FROM conversations WHERE id=?", (int(conversation_id),))
        conv = cur.fetchone()
        if not conv or int(conv["user_id"] or 0) != int(user_id):
            raise HTTPException(status_code=404, detail="conversation not found")
        cur.execute("SELECT c.id,c.parent_run_id,c.root_run_id,c.role,c.depth,c.status,c.goal,c.result,c.created_at,c.finished_at "
                    "FROM supervisor_runs c WHERE "
                    "(c.conversation_id=? AND (c.parent_run_id IS NOT NULL OR c.role='child')) "
                    "OR c.parent_run_id IN (SELECT id FROM supervisor_runs WHERE conversation_id=?) "
                    "ORDER BY c.id DESC LIMIT 100", (int(conversation_id), int(conversation_id)))
        return {"children": [dict(r) for r in cur.fetchall()]}


@router.get("/runs/{run_id}/artifacts")
def artifacts(run_id: int, user_id: int = Depends(_user)):
    run = agent_runtime.get(run_id)
    if not run or int(run.get("user_id") or 0) != int(user_id):
        raise HTTPException(status_code=404, detail="run not found")
    with db_cursor() as cur:
        cur.execute("SELECT id,kind,path,created_at FROM agent_artifacts WHERE run_id=? ORDER BY id", (int(run_id),))
        return {"artifacts": [dict(r) for r in cur.fetchall()]}


@router.get("/runs/{run_id}/artifacts/{artifact_id}")
def artifact_content(run_id: int, artifact_id: int, user_id: int = Depends(_user)):
    run = agent_runtime.get(run_id)
    if not run or int(run.get("user_id") or 0) != int(user_id):
        raise HTTPException(status_code=404, detail="run not found")
    with db_cursor() as cur:
        cur.execute("SELECT id,kind,path,content,created_at FROM agent_artifacts WHERE id=? AND run_id=?", (int(artifact_id), int(run_id)))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="artifact not found")
        data = dict(row)
        data["content"] = (data.get("content") or "")[:200000]
        return data


@router.post("/runs/{run_id}/retry")
async def retry(run_id: int, user_id: int = Depends(_user)):
    try:
        return await agent_runtime.retry_child(run_id, user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/runs/{run_id}/children/batch")
async def children_batch(run_id: int, body: dict, user_id: int = Depends(_user)):
    run = agent_runtime.get(run_id)
    if not run or int(run.get("user_id") or 0) != int(user_id):
        raise HTTPException(status_code=404, detail="run not found")
    tasks = body.get("tasks") or []
    if not isinstance(tasks, list) or not tasks:
        raise HTTPException(status_code=400, detail="tasks required")
    results = await agent_runtime.start_children(run_id, tasks, body.get("max_parallel") or 3)
    return {"results": [r if not isinstance(r, Exception) else {"ok": False, "error": str(r)} for r in results]}

@router.get("/incidents")
def incidents(parent_run_id: str = "", limit: int = 20, user_id: int = Depends(_user)):
    from ..services import incident_service
    rows = incident_service.list_for_parent(parent_run_id, limit=max(1, min(int(limit), 100))) if parent_run_id else []
    return {"incidents": rows, "parent_run_id": parent_run_id}

def _owned_conversation(conversation_id: int, user_id: int) -> bool:
    with db_cursor() as cur:
        cur.execute("SELECT user_id FROM conversations WHERE id=?", (int(conversation_id),))
        row = cur.fetchone()
    return bool(row) and int(row["user_id"] if isinstance(row, dict) else row[0]) == int(user_id)


@router.get("/orchestrator")
def get_orchestrator(conversation_id: int, user_id: int = Depends(_user)):
    from ..services import orchestrator_service
    if not _owned_conversation(conversation_id, user_id):
        raise HTTPException(status_code=404, detail="conversation not found")
    return orchestrator_service.get_session(conversation_id)


@router.post("/orchestrator")
def set_orchestrator(body: dict, user_id: int = Depends(_user)):
    from ..services import orchestrator_service
    cid = int(body.get("conversation_id") or 0)
    if not cid or not _owned_conversation(cid, user_id):
        raise HTTPException(status_code=404, detail="conversation not found")
    return orchestrator_service.select_agent(
        cid, str(body.get("selected_agent_id") or ""), int(body.get("profile_version") or 0)
    )
