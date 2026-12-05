# core/api_routes/credit_routes.py
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..services import credit_service, source_credit_service, credit_ledger_service
from .. import credit_protocol

router = APIRouter(prefix="/credits", tags=["credits"])
security = HTTPBearer()


class TransferRequest(BaseModel):
    target_sases_id: str
    amount: float
    idempotency_key: str | None = None


class ExchangeRequest(BaseModel):
    credits: float


class StakeRequest(BaseModel):
    credits: float
    duration_days: int


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = int(payload.get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")
    return user_id


@router.get("/balance")
async def get_balance(user_id: int = Depends(get_current_user)):
    balance = credit_service.get_balance(user_id)
    if balance is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    return {"balance": balance}


@router.get("/ledger")
async def get_ledger(limit: int = 50, user_id: int = Depends(get_current_user)):
    account = "user:" + str(int(user_id))
    return {"account": account, "entries": credit_ledger_service.history(account, min(max(1, limit), 200))}


@router.get("/reconcile")
async def reconcile_me(user_id: int = Depends(get_current_user)):
    drift = credit_ledger_service.reconcile_user(user_id)
    return {"ok": drift is None, "drift": drift}


@router.post("/transfer")
async def transfer_credits(body: TransferRequest, request: Request, user_id: int = Depends(get_current_user)):
    from ..db import db_cursor
    from ..services import cross_node_transfer_service, hive_event_service
    from datetime import datetime
    with db_cursor() as cur:
        cur.execute("SELECT id FROM users WHERE sases_id=?", (body.target_sases_id,))
        row = cur.fetchone()
        cur.execute("SELECT sases_id FROM users WHERE id=?", (user_id,))
        sender = cur.fetchone()
    sender_sases = sender["sases_id"] if sender else ""
    if row:
        try:
            return credit_service.transfer_local(user_id, int(row["id"]), body.amount)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    import httpx as _httpx
    from .. import config as _cfg
    _found = False
    _target_node = ""
    for _peer in (_cfg.HIVE_PEERS or []):
        try:
            _r = _httpx.get(_peer.rstrip("/") + "/hive/resolve", params={"sases_id": body.target_sases_id},
                            timeout=3, trust_env=False)
            if _r.status_code == 200 and _r.json().get("exists"):
                _found = True
                _target_node = str(_r.json().get("node_id") or "")
                break
        except Exception:
            continue
    if not _found:
        raise HTTPException(status_code=404, detail="target account not found on any peer")
    import os as _os
    if _os.environ.get("SASES_CROSS_TRANSFER_ENABLED", "").lower() not in ("1", "true", "yes"):
        raise HTTPException(status_code=503, detail="cross-node transfer is disabled until ack routing is verified")
    try:
        created = cross_node_transfer_service.create(user_id, sender_sases, body.target_sases_id, body.amount, body.idempotency_key or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    txid = created["tx_id"]
    hive_event_service.enqueue({"event_id": "credit_transfer:" + txid, "idempotency_key": "credit_transfer:" + txid,
                                "origin_node": sender_sases, "aggregate_type": "credit_transfer",
                                "aggregate_id": txid, "sequence": 0,
                                "payload": {"reply_url": str(request.base_url).rstrip("/"), "target_node": _target_node, "tx_id": txid, "idempotency_key": "credit_transfer:" + txid,
                                            "sender_sases_id": sender_sases, "target_sases_id": body.target_sases_id,
                                            "amount": float(body.amount), "credit_protocol": credit_protocol.PROTOCOL,
                                            "created_at": datetime.now().isoformat()}})
    return {"ok": True, "status": "pending", "tx_id": txid}


@router.post("/transfer/{tx_id}/retry")
async def transfer_retry(tx_id: str, request: Request, user_id: int = Depends(get_current_user)):
    from ..services import cross_node_transfer_service, hive_event_service
    tx = cross_node_transfer_service.get(tx_id)
    if not tx or int(tx.get("sender_user_id") or 0) != int(user_id):
        raise HTTPException(status_code=404, detail="transfer not found")
    if tx.get("status") != "pending":
        raise HTTPException(status_code=400, detail="transfer is not pending")
    import uuid
    eid = "credit_transfer:" + str(tx_id) + ":retry:" + uuid.uuid4().hex
    hive_event_service.enqueue({"event_id": eid, "idempotency_key": eid, "origin_node": tx.get("sender_sases") or "",
        "aggregate_type": "credit_transfer", "aggregate_id": str(tx_id), "sequence": 0,
        "payload": {"reply_url": str(request.base_url).rstrip("/"), "tx_id": str(tx_id),
                    "idempotency_key": "credit_transfer:" + str(tx_id),
                    "sender_sases_id": tx.get("sender_sases") or "", "target_sases_id": tx.get("target_sases") or "",
                    "amount": float(tx.get("amount") or 0), "credit_protocol": credit_protocol.PROTOCOL}})
    return {"ok": True, "queued": eid}


@router.get("/transfers")
async def transfer_list(user_id: int = Depends(get_current_user), limit: int = 50):
    from ..services import cross_node_transfer_service
    return {"transfers": cross_node_transfer_service.list_for_user(user_id, limit)}


@router.get("/transfer/{tx_id}")
async def transfer_status(tx_id: str, user_id: int = Depends(get_current_user)):
    from ..services import cross_node_transfer_service
    tx = cross_node_transfer_service.get(tx_id)
    if not tx or int(tx.get("sender_user_id") or 0) != int(user_id):
        raise HTTPException(status_code=404, detail="transfer not found")
    return tx


def _admin(request: Request):
    import os
    expected = os.environ.get("SASES_ADMIN_TOKEN", "").strip()
    if not expected or request.headers.get("X-SASES-Admin-Token", "") != expected:
        raise HTTPException(status_code=403, detail="admin token required")


@router.get("/admin/transfers")
async def admin_transfers(request: Request, status: str = "", limit: int = 100):
    _admin(request)
    from ..services import cross_node_transfer_service
    return {"transfers": cross_node_transfer_service.list_all(status, limit)}


@router.post("/admin/transfers/{tx_id}/settle")
async def admin_transfer_settle(tx_id: str, request: Request):
    _admin(request)
    from ..services import cross_node_transfer_service
    return cross_node_transfer_service.ack(tx_id)


@router.post("/admin/transfers/{tx_id}/refund")
async def admin_transfer_refund(tx_id: str, request: Request):
    _admin(request)
    from ..services import cross_node_transfer_service
    return cross_node_transfer_service.refund(tx_id)


@router.get("/history")
async def get_history(limit: int = 50, user_id: int = Depends(get_current_user)):
    history = credit_service.get_history(user_id, limit)
    return {"history": history}


@router.get("/source/balance")
async def source_balance(user_id: int = Depends(get_current_user)):
    return {"balance": source_credit_service.balance(user_id)}


@router.get("/source/progress")
async def source_progress(user_id: int = Depends(get_current_user)):
    return source_credit_service.progress(user_id)


@router.get("/source/history")
async def source_history(limit: int = 50, user_id: int = Depends(get_current_user)):
    return {"history": source_credit_service.history(user_id, limit)}


@router.get("/protocol")
async def protocol():
    return credit_protocol.describe()


@router.post("/exchange")
async def exchange_credits(body: ExchangeRequest, user_id: int = Depends(get_current_user)):
    credits = body.credits
    if credits <= 0:
        raise HTTPException(status_code=400, detail="积分数量必须大于0")
    # Canonical implementation lives in compute_service; keep one ledger.
    from ..services import compute_service
    result = compute_service.exchange_credits_for_compute(user_id, int(credits))
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("message") or "exchange failed")
    return {"status": "success", "credits_spent": result["credits_consumed"],
            "compute_power": result["compute_gained"],
            "compute_balance": result["compute_balance"]}


@router.post("/stake")
async def stake_credits(body: StakeRequest, user_id: int = Depends(get_current_user)):
    credits = body.credits
    days = body.duration_days
    if credits <= 0:
        raise HTTPException(status_code=400, detail="积分数量必须大于0")
    # 简单计算收益（年化10%）
    reward = credits * (0.1 * days / 365.0)
    success = credit_service.add_credit(user_id, -credits, "积分质押", f"质押 {credits} 积分 {days} 天")
    if not success:
        raise HTTPException(status_code=500, detail="质押失败")
    return {"status": "success", "staked": credits, "duration_days": days, "expected_reward": reward}
