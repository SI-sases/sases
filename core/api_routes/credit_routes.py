# core/api_routes/credit_routes.py
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..services import credit_service, source_credit_service, credit_ledger_service, credit_stake_service, credit_risk_service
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


@router.get("/risk")
async def my_risk(user_id: int = Depends(get_current_user)):
    return credit_risk_service.risk(user_id)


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
            credit_risk_service.check_transfer(user_id, int(row["id"]), body.amount)
            result = credit_service.transfer_local(user_id, int(row["id"]), body.amount)
            credit_risk_service.record_transfer(user_id, int(row["id"]), body.amount)
            return result
        except ValueError as exc:
            _kind = "circular_transfer" if "circular" in str(exc) else ("daily_limit" if "limit" in str(exc) else "self_transfer" if "yourself" in str(exc) else "transfer_rejected")
            credit_risk_service.record_event(user_id, _kind, str(exc))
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
    credit_risk_service.record_transfer(user_id, 0, body.amount)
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
    try:
        return credit_stake_service.create(user_id, body.credits, body.duration_days)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/stakes")
async def list_stakes(user_id: int = Depends(get_current_user)):
    return {"stakes": credit_stake_service.list_user(user_id)}


@router.get("/stakes/{stake_id}")
async def get_stake(stake_id: str, user_id: int = Depends(get_current_user)):
    s = credit_stake_service.get(user_id, stake_id)
    if not s:
        raise HTTPException(status_code=404, detail="stake not found")
    return s


@router.post("/stakes/{stake_id}/release")
async def release_stake(stake_id: str, user_id: int = Depends(get_current_user)):
    try:
        return credit_stake_service.release(user_id, stake_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="stake not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== 转账报价 / 确认 ====================
import uuid as _uuid
import json as _json
from datetime import datetime as _dt, timedelta as _td


class TransferQuoteRequest(BaseModel):
    target_sases_id: str
    amount: float


class TransferConfirmRequest(BaseModel):
    quote_id: str


def _ensure_quote_table() -> None:
    from ..db import db_cursor
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS credit_transfer_quotes (
                quote_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                target_sases_id TEXT NOT NULL,
                amount REAL NOT NULL,
                target_node TEXT NOT NULL DEFAULT '',
                cross_node INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                result_json TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
        """)


def _resolve_target_node(target_sases_id: str) -> tuple[bool, str]:
    from ..db import db_cursor
    from .. import config as _cfg
    import httpx as _httpx
    with db_cursor() as cur:
        cur.execute("SELECT id FROM users WHERE sases_id=?", (target_sases_id,))
        if cur.fetchone():
            return True, "local"
    for peer in (_cfg.HIVE_PEERS or []):
        try:
            r = _httpx.get(peer.rstrip("/") + "/hive/resolve", params={"sases_id": target_sases_id}, timeout=3, trust_env=False)
            if r.status_code == 200 and r.json().get("exists"):
                return True, str(r.json().get("node_id") or peer)
        except Exception:
            continue
    return False, ""


@router.post("/transfer/quote")
async def transfer_quote(body: TransferQuoteRequest, user_id: int = Depends(get_current_user)):
    _ensure_quote_table()
    amount = float(body.amount or 0)
    target = (body.target_sases_id or "").strip()
    if amount <= 0:
        raise HTTPException(status_code=400, detail="amount must be positive")
    if not target:
        raise HTTPException(status_code=400, detail="target required")
    from ..db import db_cursor
    with db_cursor() as cur:
        cur.execute("SELECT sases_id FROM users WHERE id=?", (user_id,))
        row = cur.fetchone()
    if row and row["sases_id"] == target:
        raise HTTPException(status_code=400, detail="cannot transfer to yourself")
    exists, target_node = _resolve_target_node(target)
    if not exists:
        raise HTTPException(status_code=404, detail="target account not found")
    cross = target_node != "local"
    if cross:
        import os as _os
        if _os.environ.get("SASES_CROSS_TRANSFER_ENABLED", "").lower() not in ("1", "true", "yes"):
            raise HTTPException(status_code=503, detail="cross-node transfer is disabled")
    quote_id = "q_" + _uuid.uuid4().hex
    now = _dt.now()
    expires = now + _td(minutes=5)
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO credit_transfer_quotes(quote_id,user_id,target_sases_id,amount,target_node,cross_node,status,created_at,expires_at) VALUES(?,?,?,?,?,?,?,?,?)",
                    (quote_id, user_id, target, amount, target_node, 1 if cross else 0, "pending", now.isoformat(), expires.isoformat()))
    return {"quote_id": quote_id, "target_sases_id": target, "amount": amount, "target_node": target_node,
            "cross_node": cross, "can_transfer": True, "expires_at": expires.isoformat()}


@router.get("/transfer/quote/{quote_id}")
async def transfer_quote_status(quote_id: str, user_id: int = Depends(get_current_user)):
    _ensure_quote_table()
    from ..db import db_cursor
    with db_cursor() as cur:
        cur.execute("SELECT * FROM credit_transfer_quotes WHERE quote_id=? AND user_id=?", (quote_id, user_id))
        r = cur.fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="quote not found")
    d = dict(r)
    try:
        d["result"] = _json.loads(d.pop("result_json") or "{}")
    except Exception:
        d["result"] = {}
    d["cross_node"] = bool(d.get("cross_node"))
    return d


@router.post("/transfer/confirm")
async def transfer_confirm(body: TransferConfirmRequest, request: Request, user_id: int = Depends(get_current_user)):
    _ensure_quote_table()
    from ..db import db_cursor
    with db_cursor() as cur:
        cur.execute("SELECT * FROM credit_transfer_quotes WHERE quote_id=? AND user_id=?", (body.quote_id, user_id))
        r = cur.fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="quote not found")
    q = dict(r)
    if q["status"] == "confirmed":
        return {"ok": True, "quote_id": q["quote_id"], "status": "confirmed", "result": _json.loads(q.get("result_json") or "{}")}
    if q["status"] != "pending":
        raise HTTPException(status_code=400, detail="quote is not pending")
    if _dt.fromisoformat(q["expires_at"]) < _dt.now():
        with db_cursor(commit=True) as cur:
            cur.execute("UPDATE credit_transfer_quotes SET status='expired' WHERE quote_id=?", (q["quote_id"],))
        raise HTTPException(status_code=400, detail="quote expired")
    try:
        result = await transfer_credits(TransferRequest(target_sases_id=q["target_sases_id"], amount=float(q["amount"]), idempotency_key=q["quote_id"]), request, user_id)
    except HTTPException:
        with db_cursor(commit=True) as cur:
            cur.execute("UPDATE credit_transfer_quotes SET status='failed' WHERE quote_id=?", (q["quote_id"],))
        raise
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE credit_transfer_quotes SET status='confirmed', result_json=? WHERE quote_id=?", (_json.dumps(result, ensure_ascii=False), q["quote_id"]))
    return {"ok": True, "quote_id": q["quote_id"], "status": "confirmed", "result": result}


@router.post("/admin/stakes/{stake_id}/slash")
async def admin_slash_stake(stake_id: str, request: Request):
    _admin(request)
    try:
        return credit_stake_service.slash(stake_id, "admin slash")
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="stake not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
