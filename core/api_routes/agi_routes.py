# core/api_routes/agi_routes.py
import json
import os
import urllib.request
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..services import agi_service

router = APIRouter(prefix="/agi", tags=["agi"])
security = HTTPBearer()


class AGIRequest(BaseModel):
    task_type: str
    content: str
    media_data: Optional[str] = None


class AskRequest(BaseModel):
    text: str
    conversation_id: int | None = None
    history: list[str] | None = None


class FrontendEventRequest(BaseModel):
    event: str
    error: str = ""
    page: str = ""
    url: str = ""
    extra: dict | None = None


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = int(payload.get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")
    return user_id


def _main_agi_token() -> str:
    token = os.environ.get("SASES_AGI_TOKEN", "").strip()
    if token:
        return token
    path = Path(os.environ.get("SASES_AGI_TOKEN_FILE", str(Path("data") / "agi.token")))
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    # The fleet/provisioning token is installed under this name on the HZ host.
    fallback = Path("data") / "agi.fleet.token"
    return fallback.read_text(encoding="utf-8").strip() if fallback.exists() else ""


def _main_request(method: str, path: str, body: dict | None = None) -> dict:
    base = os.environ.get("SASES_AGI_URL", "http://127.0.0.1:8099").rstrip("/")
    token = _main_agi_token()
    if not token:
        raise HTTPException(status_code=503, detail="main AGI token is not configured")
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Accept": "application/json", "X-SASES-AGI-Token": token}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"main AGI unavailable: {exc}") from exc


@router.websocket("/ws/approvals")
async def approvals_ws(websocket: WebSocket):
    import asyncio
    await websocket.accept()
    last = ""
    try:
        while True:
            try:
                data = _main_request("GET", "/approvals")
                payload = json.dumps(data, ensure_ascii=False, sort_keys=True)
                if payload != last:
                    await websocket.send_text(payload)
                    last = payload
            except Exception as exc:  # noqa: BLE001
                await websocket.send_text(json.dumps({"error": str(exc)}))
            await asyncio.sleep(5)
    except WebSocketDisconnect:
        return


@router.get("/approvals")
async def list_approvals(user_id: int = Depends(get_current_user)):
    try:
        return _main_request("GET", "/approvals")
    except HTTPException as exc:
        # Main AGI may be intentionally unavailable on a client node.
        # Do not make the browser log a 503 every poll.
        return {"approvals": [], "available": False, "reason": str(exc.detail)}



def _local_agents(user_id):
    from core.db import db_cursor
    out = []
    try:
        with db_cursor() as cur:
            cur.execute("SELECT id,name,provider FROM model_configs WHERE user_id=? ORDER BY priority,id", (user_id,))
            for r in cur.fetchall():
                out.append({
                    "agent_id": r["id"] if isinstance(r, dict) else r[0],
                    "id": r["id"] if isinstance(r, dict) else r[0],
                    "name": (r["name"] if isinstance(r, dict) else r[1]) or "Agent",
                    "type": "api",
                    "kind": "agent",
                    "status": "idle",
                })
    except Exception:
        pass
    return out or [{"agent_id": "__main_agi__", "id": "__main_agi__", "name": "主 AGI", "type": "main_agi", "kind": "main", "status": "idle"}]


@router.get("/agents")
async def list_agents(user_id: int = Depends(get_current_user)):
    try:
        return _main_request("GET", "/agents")
    except HTTPException:
        return {"agents": _local_agents(user_id), "local": True}


@router.get("/background-tasks")
async def background_tasks(user_id: int = Depends(get_current_user)):
    try:
        data = _main_request("GET", "/agents")
    except HTTPException:
        return {"tasks": [], "active": 0, "local": True}
    agents = [a for a in data.get("agents", []) if a.get("kind") not in ("subagent", "")]
    return {"tasks": agents, "active": sum(1 for a in agents if a.get("status") == "active")}


@router.get("/agents/{agent_id}")
async def get_agent(agent_id: str, user_id: int = Depends(get_current_user)):
    return _main_request("GET", f"/agents/{agent_id}")


@router.get("/agents/{agent_id}/messages")
async def agent_messages(agent_id: str, user_id: int = Depends(get_current_user)):
    return _main_request("GET", f"/agents/{agent_id}/messages")


@router.get("/agents/{agent_id}/wait")
async def agent_wait(agent_id: str, timeout: int = 20, user_id: int = Depends(get_current_user)):
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_main_request, "GET",
                                   f"/agents/{agent_id}/wait?timeout={max(0, min(timeout, 60))}")


@router.post("/operator/chat")
async def operator_chat(body: dict, user_id: int = Depends(get_current_user)):
    return _main_request("POST", "/operator/chat", {
        "text": str(body.get("text") or ""),
        "session_id": int(body.get("session_id") or 0),
        "user_id": user_id,
        "conversation_id": int(body.get("conversation_id") or 0),
    })


@router.post("/backlog/{task_id}/action")
async def backlog_action(task_id: int, body: dict, user_id: int = Depends(get_current_user)):
    return _main_request("POST", f"/backlog/{task_id}/action", body)


@router.get("/backlog")
async def backlog(user_id: int = Depends(get_current_user)):
    try:
        return _main_request("GET", "/backlog")
    except HTTPException:
        return {"items": [], "local": True}


@router.get("/observability/agents")
async def observability_agents(user_id: int = Depends(get_current_user)):
    try:
        return _main_request("GET", "/observability/agents")
    except HTTPException:
        return {"agents": _local_agents(user_id), "local": True}


@router.get("/agents/{agent_id}/trace")
async def agent_trace(agent_id: str, user_id: int = Depends(get_current_user)):
    return _main_request("GET", f"/agents/{agent_id}/trace")


@router.get("/agents/{agent_id}/result")
async def agent_result(agent_id: str, user_id: int = Depends(get_current_user)):
    return _main_request("GET", f"/agents/{agent_id}/result")


@router.post("/context/build")
async def build_context(body: dict, user_id: int = Depends(get_current_user)):
    return _main_request("POST", "/context/build", body)


@router.get("/context/by-conversation")
async def context_by_conversation(conversation_id: int,
                                  user_id: int = Depends(get_current_user)):
    return _main_request("GET", f"/context/by-conversation?conversation_id={conversation_id}")


@router.get("/platform/quota")
async def platform_quota(platform: str = "", user_id: int = Depends(get_current_user)):
    q = f"?platform={platform}" if platform else ""
    return _main_request("GET", "/platform/quota" + q)


@router.get("/feedback/inbox")
async def feedback_inbox(limit: int = 20, user_id: int = Depends(get_current_user)):
    from core.services import feedback_inbox_service
    items = feedback_inbox_service.recent(limit=max(1, min(int(limit or 20), 100)))
    return {"items": items, "count": len(items)}


@router.get("/notifications")
async def notifications(after: int = 0, conversation_id: int | None = None,
                        user_id: int = Depends(get_current_user)):
    q = f"/notifications?after={max(0, after)}"
    if conversation_id is not None:
        q += f"&conversation_id={conversation_id}"
    try:
        return _main_request("GET", q)
    except HTTPException:
        # Notifications are optional for standalone clients; never break the UI poll.
        return {"notifications": []}


@router.post("/notifications/read")
async def notifications_read(body: dict, user_id: int = Depends(get_current_user)):
    return _main_request("POST", "/notifications/read", {"ids": body.get("ids") or []})


@router.get("/context/{context_id}")
async def get_context(context_id: str, user_id: int = Depends(get_current_user)):
    return _main_request("GET", f"/context/{context_id}")


@router.get("/context/{context_id}/render")
async def render_context(context_id: str, budget: int = 4000,
                         user_id: int = Depends(get_current_user)):
    return _main_request("GET", f"/context/{context_id}/render?budget={max(500, min(budget, 16000))}")


@router.post("/agents/{agent_id}/message")
async def agent_message(agent_id: str, body: dict, user_id: int = Depends(get_current_user)):
    return _main_request("POST", f"/agents/{agent_id}/message", {
        "message": str(body.get("message") or ""),
    })


@router.post("/agents/fork")
async def fork_agent(body: dict, user_id: int = Depends(get_current_user)):
    return _main_request("POST", "/agents/fork", body)


@router.post("/agents/{agent_id}/cancel")
async def agent_cancel(agent_id: str, user_id: int = Depends(get_current_user)):
    return _main_request("POST", f"/agents/{agent_id}/cancel", {})


@router.post("/worker/run")
async def worker_run(user_id: int = Depends(get_current_user)):
    from starlette.concurrency import run_in_threadpool
    # Keep the event loop free: the worker calls back into this app for /health.
    return await run_in_threadpool(_main_request, "POST", "/worker/run", {})


@router.get("/worker/status")
async def worker_status(user_id: int = Depends(get_current_user)):
    return _main_request("GET", "/worker/status")


@router.get("/local-worker/status")
async def local_worker_status(user_id: int = Depends(get_current_user)):
    try:
        return _main_request("GET", "/local-worker/status")
    except HTTPException:
        return {"status": "local", "workers": 0, "local": True}


@router.post("/approvals/decide")
async def decide_approval(body: dict, user_id: int = Depends(get_current_user)):
    return _main_request("POST", "/approvals/decide", {
        "id": int(body.get("id") or 0),
        "decision": str(body.get("decision") or ""),
        "decided_by": f"user:{user_id}",
    })




def _pending_feedback_text(limit=8, user_id=None):
    """Pull unread main-AGI feedback into the next chat turn."""
    lines = []
    seen = set()
    for channel in ("user", "dsh"):
        try:
            data = _main_request("GET", f"/feedback/pending?channel={channel}")
            for item in (data.get("items") or [])[:limit]:
                item_id = item.get("id")
                if item_id in seen:
                    continue
                seen.add(item_id)
                text = str(item.get("message") or "").strip()
                if text:
                    lines.append("- " + text[:800])
        except Exception:
            continue
    try:
        from core.db import db_cursor
        import json as _json
        with db_cursor() as cur:
            q = ("SELECT a.run_id,a.step_id,a.tool_id,a.created_at,r.conversation_id,p.args AS pending_args "
                 "FROM approvals a JOIN supervisor_runs r ON r.id=a.run_id "
                 "LEFT JOIN agent_pending_tools p ON p.run_id=a.run_id AND p.step_id=a.step_id AND p.status='pending' "
                 "WHERE a.decision='pending'")
            args = ()
            if user_id:
                q += " AND r.user_id=?"
                args = (int(user_id),)
            q += " ORDER BY a.id DESC LIMIT ?"
            cur.execute(q, args + (int(limit),))
            for row in cur.fetchall():
                row = dict(row)
                try:
                    pa = _json.loads(row.get("pending_args") or "{}")
                except Exception:
                    pa = {}
                target = str(pa.get("file_path") or pa.get("command") or "")[:200]
                high = target.replace("\\", "/").lower().startswith(("core/", "scripts/", "launcher/", ".git/"))
                lines.append("- [待审批] run #" + str(row.get("run_id")) + " " + str(row.get("tool_id")) +
                             " " + target + "；建议：" + ("拒绝" if high else "允许一次"))
    except Exception:
        pass
    try:
        from core.services import agent_feedback_service
        for item in agent_feedback_service.list_items(status="open", limit=limit):
            lines.append("- [" + str(item.get("severity") or "P2") + "] " +
                         str(item.get("role") or "agent") + " " +
                         str(item.get("failure_type") or "") + ": " +
                         str(item.get("root_cause") or item.get("proposal") or "")[:400])
            try:
                agent_feedback_service.update_status(item.get("id"), "delivered")
            except Exception:
                pass
    except Exception:
        pass
    try:
        from core.services import feedback_inbox_service
        local_items = feedback_inbox_service.pending(limit=limit)
        for item in local_items:
            lines.append("- [" + str(item.get("severity") or "P2") + "] " + str(item.get("title") or "") +
                         ": " + str(item.get("body") or "")[:500])
        feedback_inbox_service.mark_delivered([int(i["id"]) for i in local_items])
    except Exception:
        pass
    if not lines:
        return ""
    return "[待处理反馈]\n" + "\n".join(lines[:limit]) + "\n\n"


@router.post("/ask")
async def ask_main_agi(body: AskRequest, user_id: int = Depends(get_current_user)):
    """Proxy the chat window to the user's main AGI control plane."""
    base = os.environ.get("SASES_AGI_URL", "http://127.0.0.1:8099").rstrip("/")
    token = _main_agi_token()
    if not token:
        raise HTTPException(status_code=503, detail="main AGI token is not configured")
    text = _pending_feedback_text(user_id=user_id) + body.text
    req = urllib.request.Request(
        base + "/ask",
        data=json.dumps({"text": text, "conversation_id": body.conversation_id, "history": body.history or []}).encode(),
        headers={"Content-Type": "application/json", "X-SASES-AGI-Token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"main AGI unavailable: {exc}") from exc


@router.post("/frontend-event")
async def frontend_event(body: FrontendEventRequest, user_id: int = Depends(get_current_user)):
    """Forward a PII-free frontend error/event to the main AGI event store."""
    base = os.environ.get("SASES_AGI_URL", "http://127.0.0.1:8099").rstrip("/")
    token = _main_agi_token()
    if not token:
        return {"accepted": False, "reason": "main AGI token not configured"}
    message = {
        "type": "agi.event",
        "node_id": "frontend",
        "scope": "local",
        "kind": "client",
        "severity": "error" if body.event in {"frontend_error", "unhandled_rejection"} else "info",
        "payload": {"message": body.event + ": " + body.error, "page": body.page, "url": body.url,
                    "extra": body.extra or {}},
        "evidence": {"source": "frontend", "user_id": user_id},
    }
    req = urllib.request.Request(
        base + "/events",
        data=json.dumps(message).encode(),
        headers={"Content-Type": "application/json", "X-SASES-AGI-Token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return {"accepted": True, "main_agi": json.loads(resp.read().decode("utf-8") or "{}")}
    except Exception as exc:  # noqa: BLE001
        return {"accepted": False, "reason": f"main AGI unavailable: {exc}"}


@router.post("/execute")
async def execute_agi(body: AGIRequest, user_id: int = Depends(get_current_user)):
    try:
        result = await agi_service.execute_agi_task(body.task_type, body.content, body.media_data)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
