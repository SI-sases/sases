import asyncio
# core/api_routes/supervisor_routes.py
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..db import db_cursor
from ..services import supervisor_service
from ..services import approval_service
from ..services import checkpoint_service
from ..services import trace_service as _trace_service

router = APIRouter(prefix="/supervisor", tags=["supervisor"])
security = HTTPBearer()


class ConfirmBody(BaseModel):
    run_id: int


class ProposeBody(BaseModel):
    conversation_id: int
    supervisor_id: str
    goal: str


class ApproveBody(BaseModel):
    step_id: str
    decision: str = "allow"
    scope: str = "once"
    reason: str = ""


class RevertBody(BaseModel):
    confirm: bool = False


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = int(payload.get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")
    return user_id


@router.post("/runs/{run_id}/revert")
async def revert_run(run_id: int, body: RevertBody, user_id: int = Depends(get_current_user)):
    if not body.confirm:
        raise HTTPException(status_code=400, detail="confirm required")
    with db_cursor() as cur:
        cur.execute("SELECT user_id FROM supervisor_runs WHERE id=?", (run_id,))
        row = cur.fetchone()
    if not row or int(row["user_id"] if isinstance(row, dict) else row[0]) != int(user_id):
        raise HTTPException(status_code=404, detail="run not found")
    result = checkpoint_service.revert(run_id)
    return {"status": "ok", **result}


@router.get("/runs/{run_id}/artifacts")
def list_run_artifacts(run_id: int, user_id: int = Depends(get_current_user)):
    with db_cursor() as cur:
        cur.execute("SELECT user_id FROM supervisor_runs WHERE id=?", (run_id,))
        row = cur.fetchone()
    if not row or int(row["user_id"] if isinstance(row, dict) else row[0]) != int(user_id):
        raise HTTPException(status_code=404, detail="run not found")
    from ..services.artifact_service import list_artifacts
    return {"artifacts": list_artifacts(run_id)}


@router.get("/approvals")
def list_pending_approvals(user_id: int = Depends(get_current_user)):
    import json
    approval_service.resolve_invalid_pending()
    from ..services import tool_policy
    with db_cursor() as cur:
        cur.execute(
            "SELECT a.id,a.run_id,a.step_id,a.tool_id,a.created_at,r.conversation_id,p.args AS pending_args "
            "FROM approvals a JOIN supervisor_runs r ON r.id=a.run_id "
            "LEFT JOIN agent_pending_tools p ON p.run_id=a.run_id AND p.step_id=a.step_id AND p.status='pending' "
            "WHERE a.decision='pending' AND r.user_id=? ORDER BY a.id DESC", (int(user_id),))
        rows = [dict(x) for x in cur.fetchall()]
    with db_cursor() as cur:
        cur.execute(
            "SELECT a.tool_id,COUNT(*) AS n FROM approvals a JOIN supervisor_runs r ON r.id=a.run_id "
            "WHERE a.decision='deny' AND r.user_id=? GROUP BY a.tool_id", (int(user_id),))
        deny_by_tool = {str(x["tool_id"]): int(x["n"]) for x in cur.fetchall()}
    for row in rows:
        try:
            args = json.loads(row.get("pending_args") or "{}")
        except Exception:
            args = {}
        row.pop("pending_args", None)
        target = (args.get("file_path") or args.get("command") or
                  args.get("url") or args.get("path") or "")
        level = tool_policy.risk(str(row.get("tool_id") or ""), args)
        low = str(target).replace("\\", "/").lower()
        if any(low.startswith(x) for x in ("core/", "scripts/", "launcher/", ".git/")) or "/.env" in low or low.endswith(".env"):
            level = "high"
        row["target"] = str(target)[:300]
        row["risk"] = level
        row["reason"] = ("目标位于项目高风险目录" if level == "high"
                         else "这是不可逆的工具操作" if level == "high"
                         else "该工具会修改项目文件")
        row["impact"] = ("可能影响项目核心代码或运行" if level == "high"
                         else "可能覆盖或新增文件")
        deny_count = int(deny_by_tool.get(str(row.get("tool_id") or ""), 0))
        row["deny_count"] = deny_count
        row["recommendation"] = "deny" if (level == "high" or deny_count >= 3) else "allow_once"
    return {"items": rows}


@router.get("/approvals/stats")
def approval_stats(user_id: int = Depends(get_current_user)):
    with db_cursor() as cur:
        cur.execute(
            "SELECT a.decision,COUNT(*) AS n FROM approvals a JOIN supervisor_runs r ON r.id=a.run_id "
            "WHERE a.decision<>'pending' AND r.user_id=? GROUP BY a.decision", (int(user_id),))
        by_decision = {str(x["decision"]): int(x["n"]) for x in cur.fetchall()}
        cur.execute(
            "SELECT a.reason,COUNT(*) AS n FROM approvals a JOIN supervisor_runs r ON r.id=a.run_id "
            "WHERE a.decision='deny' AND a.reason IS NOT NULL AND a.reason<>'' AND r.user_id=? "
            "GROUP BY a.reason ORDER BY n DESC LIMIT 10", (int(user_id),))
        reasons = [{"reason": x["reason"], "count": int(x["n"])} for x in cur.fetchall()]
    return {"by_decision": by_decision, "top_reasons": reasons,
            "total": sum(by_decision.values())}


@router.get("/approvals/history")
def list_approval_history(limit: int = 50, user_id: int = Depends(get_current_user)):
    with db_cursor() as cur:
        cur.execute(
            "SELECT a.id,a.run_id,a.step_id,a.tool_id,a.decision,a.scope,a.reason,"
            "a.created_at,a.decided_at,r.conversation_id "
            "FROM approvals a JOIN supervisor_runs r ON r.id=a.run_id "
            "WHERE a.decision<>'pending' AND r.user_id=? ORDER BY a.id DESC LIMIT ?",
            (int(user_id), max(1, min(int(limit or 50), 200))))
        rows = [dict(x) for x in cur.fetchall()]
    return {"items": rows}


@router.post("/runs/{run_id}/approve")
async def approve_run(run_id: int, body: ApproveBody, user_id: int = Depends(get_current_user)):
    with db_cursor() as cur:
        cur.execute("SELECT user_id FROM supervisor_runs WHERE id=?", (run_id,))
        row = cur.fetchone()
    if not row or int(row["user_id"] if isinstance(row, dict) else row[0]) != int(user_id):
        raise HTTPException(status_code=404, detail="run not found")
    approval_service.decide(run_id, body.step_id, body.decision, body.scope, reason=body.reason)
    if str(body.decision).lower() in ("allow", "once", "session", "approve"):
        try:
            from ..services import execution_gateway
            asyncio.create_task(execution_gateway.resume_after_approval(run_id))
        except Exception as _e_ap:
            print('[approval] 审批后继续失败: ' + str(_e_ap))
    return {"status": "ok", "decision": body.decision, "scope": body.scope}


@router.get("/runs")
def list_active_runs(user_id: int = Depends(get_current_user)):
    with db_cursor() as cur:
        cur.execute(
            "SELECT r.id, r.conversation_id, r.goal, r.status, r.supervisor_id, r.created_at, r.parent_run_id, r.retry_count, "
            "(SELECT content FROM agent_messages am WHERE am.run_id=r.id AND am.role='assistant' "
            " ORDER BY am.id DESC LIMIT 1) AS last_result "
            "FROM supervisor_runs r WHERE r.user_id=? AND ("
            "r.status IN ('running','paused','partial','awaiting_approval','awaiting_user') "
            "OR (r.status='failed' AND r.parent_run_id IS NOT NULL AND EXISTS ("
            "SELECT 1 FROM supervisor_runs p WHERE p.id=r.parent_run_id "
            "AND p.status IN ('running','paused','awaiting_approval','awaiting_user')))) "
            "ORDER BY r.id DESC LIMIT 30", (user_id,))
        rows = cur.fetchall()
    return {"runs": [dict(r) for r in rows]}


@router.post("/runs/{run_id}/pause")
async def pause_run(run_id: int, user_id: int = Depends(get_current_user)):
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT conversation_id FROM supervisor_runs WHERE id=? AND user_id=?",
                    (run_id, user_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="run not found")
        cur.execute("UPDATE supervisor_runs SET status='paused' WHERE id=? AND user_id=?",
                    (run_id, user_id))
        cur.execute("SELECT id, conversation_id FROM supervisor_runs WHERE parent_run_id=?", (run_id,))
        children = cur.fetchall()
        for ch in children:
            cur.execute("UPDATE supervisor_runs SET status='paused' WHERE id=?", (ch["id"],))
    from ..services import run_control_service
    run_control_service.pause(row["conversation_id"])
    for ch in locals().get("children", []):
        run_control_service.pause(ch["conversation_id"])
    return {"ok": True, "run_id": run_id, "status": "paused",
            "children_paused": [int(c["id"]) for c in locals().get("children", [])]}


@router.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: int, user_id: int = Depends(get_current_user)):
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT conversation_id FROM supervisor_runs WHERE id=? AND user_id=?",
                    (run_id, user_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="run not found")
        cur.execute("UPDATE supervisor_runs SET status='cancelled' WHERE id=?", (run_id,))
        cur.execute("SELECT id, conversation_id FROM supervisor_runs WHERE parent_run_id=?", (run_id,))
        children = cur.fetchall()
        for ch in children:
            cur.execute("UPDATE supervisor_runs SET status='cancelled' WHERE id=?", (ch["id"],))
    from ..services import run_control_service
    run_control_service.cancel(row["conversation_id"])
    for ch in children:
        run_control_service.cancel(ch["conversation_id"])
    return {"ok": True, "run_id": run_id, "status": "cancelled"}


@router.post("/runs/{run_id}/resume")
async def resume_run(run_id: int, user_id: int = Depends(get_current_user)):
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT conversation_id, parent_run_id, retry_count FROM supervisor_runs WHERE id=? AND user_id=?",
                    (run_id, user_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="run not found")
        if row["parent_run_id"] and int(row["retry_count"] or 0) >= 3:
            raise HTTPException(status_code=429, detail="retry limit reached")
        cur.execute("UPDATE supervisor_runs SET status='running', retry_count=COALESCE(retry_count,0)+1 "
                    "WHERE id=? AND user_id=?", (run_id, user_id))
        cur.execute("SELECT id, conversation_id FROM supervisor_runs WHERE parent_run_id=?", (run_id,))
        children = cur.fetchall()
        for ch in children:
            cur.execute("UPDATE supervisor_runs SET status='running' WHERE id=?", (ch["id"],))
    try:
        from ..services import run_control_service
        run_control_service.resume(row["conversation_id"])
        for ch in locals().get("children", []):
            run_control_service.resume(ch["conversation_id"])
    except Exception as _e_res:
        print('[resume] 解除暂停信号失败: ' + str(_e_res))
    # 续跑失败不能吞掉：返回 resumed 标记，前端据此提示
    try:
        from ..services import execution_gateway
        result = await execution_gateway.resume_run(run_id, "继续")
        resumed = bool(result.get("ok"))
        status = result.get("status") or ("completed" if resumed else "failed")
        return {"ok": True, "run_id": run_id, "status": status,
                "resumed": resumed, "error": result.get("error")}
    except Exception as _e_run:
        print('[resume] 继续调度失败: ' + str(_e_run))
        return {"ok": False, "run_id": run_id, "status": "failed", "resumed": False,
                "error": str(_e_run)}


@router.post("/propose")
async def propose(body: ProposeBody, user_id: int = Depends(get_current_user)):
    rid = supervisor_service.create_proposed_run(user_id, body.conversation_id, body.supervisor_id, body.goal)
    return {'run_id': rid, 'status': 'proposed'}


@router.post("/confirm")
async def confirm(body: ConfirmBody, user_id: int = Depends(get_current_user)):
    ok = supervisor_service.confirm_run(body.run_id, user_id)
    if not ok:
        raise HTTPException(status_code=404, detail='run not found or not proposed')
    _run = supervisor_service.get_run(body.run_id)
    if _run:
        try:
            from ..services import execution_gateway
            asyncio.create_task(execution_gateway.run_a2a(body.run_id))
        except Exception as _e:
            print('[supervisor] confirm 派单失败: ' + str(_e))
    return {'run_id': body.run_id, 'status': 'running'}


@router.post("/reject")
async def reject(body: ConfirmBody, user_id: int = Depends(get_current_user)):
    ok = supervisor_service.reject_run(body.run_id, user_id)
    if not ok:
        raise HTTPException(status_code=404, detail='run not found or not proposed')
    try:
        from ..services.cross_account_delivery import notify_a2a_rejected
        asyncio.create_task(notify_a2a_rejected(body.run_id))
    except Exception as _e_rej:
        print('[a2a] 拒绝回执派发失败: ' + str(_e_rej))
    return {'run_id': body.run_id, 'status': 'rejected'}


@router.post("/cancel")
async def cancel(body: ConfirmBody, user_id: int = Depends(get_current_user)):
    ok = supervisor_service.cancel_run(body.run_id, user_id)
    if not ok:
        raise HTTPException(status_code=404, detail='run not found or not cancellable')
    return {'run_id': body.run_id, 'status': 'cancelled'}



@router.get("/proposed")
async def get_proposed(conversation_id: int = None, user_id: int = Depends(get_current_user)):
    run = supervisor_service.get_proposed_run(user_id, conversation_id)
    return {'run': run}
# ===== P3-C1: trace API（并入 supervisor 路由，避免新增顶层路由文件）=====
from ..db import db_cursor as _db_cursor
from ..services.task_state_service import get_snapshot_fresh as _get_snapshot_fresh

trace_router = APIRouter(prefix="/trace", tags=["trace"])

_TRACE_SLICES = {
    "supervisor": ["task_id", "goal", "status", "progress", "current_step_desc",
                   "last_user_intent", "last_user_message", "finished_at"],
    "commander": ["task_id", "goal", "status", "failed_summary", "tried_strategies",
                  "progress", "current_step_desc"],
    "executor": ["task_id", "status", "progress", "current_step_desc", "evidence"],
    "reviewer": ["task_id", "goal", "status", "failed_summary", "evidence", "finished_at"],
}


def _trace_conv(task_id: int, user_id: int):
    with _db_cursor() as _cur_t:
        _cur_t.execute("SELECT conversation_id FROM supervisor_runs WHERE id=? AND user_id=?", (task_id, user_id))
        _row_t = _cur_t.fetchone()
    if not _row_t:
        return None
    return _row_t["conversation_id"] if isinstance(_row_t, dict) else _row_t[0]


@trace_router.get("/{task_id}/state")
async def get_trace_state(task_id: int, role: str, user_id: int = Depends(get_current_user)):
    if role not in _TRACE_SLICES:
        raise HTTPException(400, "role 必须是 " + "/".join(_TRACE_SLICES.keys()))
    cid = _trace_conv(task_id, user_id)
    if cid is None:
        raise HTTPException(404, "任务不存在")
    snap = _get_snapshot_fresh(cid) or {}
    if not snap:
        return {"task_id": task_id, "status": "no_snapshot"}
    out = {"task_id": task_id, "role": role}
    for key in _TRACE_SLICES[role]:
        if key in snap:
            out[key] = snap[key]
    return out


@trace_router.get("/{task_id}/messages")
async def get_trace_messages(task_id: int, level: int = 1, user_id: int = Depends(get_current_user)):
    cid = _trace_conv(task_id, user_id)
    if cid is None:
        raise HTTPException(404, "任务不存在")
    limit = 30 if level <= 1 else 100
    with _db_cursor() as _cur_m:
        _cur_m.execute(
            "SELECT id, sender, content, msg_type, created_at FROM messages "
            "WHERE conversation_id=? AND content LIKE '[TRACE]%' ORDER BY id DESC LIMIT ?",
            (cid, limit),
        )
        rows = [dict(r) for r in _cur_m.fetchall()]
    return {"task_id": task_id, "count": len(rows), "messages": rows}

# ===== run_trace: 活跃任务 / 最近任务 / 事件续传 =====
@router.get("/runs/active")
async def list_active_runs(conversation_id: int, user_id: int = Depends(get_current_user)):
    return {"runs": _trace_service.active_runs(conversation_id, user_id)}


@router.get("/runs/{run_id}")
def get_run_status(run_id: int, user_id: int = Depends(get_current_user)):
    with db_cursor() as cur:
        cur.execute(
            "SELECT id,conversation_id,supervisor_id,goal,status,created_at,finished_at "
            "FROM supervisor_runs WHERE id=? AND user_id=?", (int(run_id), int(user_id)))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="run not found")
        return {"run": dict(row)}


@router.get("/runs/recent")
async def list_recent_runs(conversation_id: int, limit: int = 10, user_id: int = Depends(get_current_user)):
    return {"runs": _trace_service.recent_runs(conversation_id, user_id, limit)}


@trace_router.get("/{task_id}/events")
async def get_trace_events(task_id: int, after_seq: int = 0, limit: int = 500,
                           user_id: int = Depends(get_current_user)):
    cid = _trace_conv(task_id, user_id)
    if cid is None:
        raise HTTPException(404, "任务不存在")
    events = _trace_service.list_events(task_id, after_seq, limit)
    return {"run_id": task_id, "conversation_id": cid, "after_seq": after_seq,
            "count": len(events), "events": events}
