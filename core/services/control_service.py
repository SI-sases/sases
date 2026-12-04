"""A/B device control commands with grants, nonce and leases."""
from __future__ import annotations
import json, secrets, time
from core.db import db_cursor
from core.services import device_grant_service
from core.client_ops import ALLOWED_ACTIONS

TERMINAL = {"done", "failed", "cancelled"}
LEASE_SECONDS = 60

def _now(): return time.strftime("%Y-%m-%dT%H:%M:%S")

def ensure_schema():
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS control_commands (
            id TEXT PRIMARY KEY, device_id TEXT NOT NULL, from_user_id INTEGER NOT NULL,
            grant_id INTEGER, action TEXT NOT NULL, payload TEXT, nonce TEXT UNIQUE,
            lease_until TEXT, status TEXT NOT NULL DEFAULT 'pending', result TEXT,
            created_at TEXT NOT NULL, finished_at TEXT)""")

def send(from_user_id: int, device_id: str, action: str, payload: dict | None = None,
         grant_id: int | None = None, nonce: str | None = None) -> dict:
    ensure_schema()
    if action not in ALLOWED_ACTIONS:
        raise ValueError("action not allowed")
    if not device_grant_service.allowed(from_user_id, device_id, "control"):
        raise PermissionError("control not granted")
    nonce = str(nonce or secrets.token_hex(16))
    cid = "ctl_" + secrets.token_hex(8)
    now = _now()
    with db_cursor(commit=True) as cur:
        try:
            cur.execute("INSERT INTO control_commands(id,device_id,from_user_id,grant_id,action,payload,nonce,status,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                        (cid, str(device_id), int(from_user_id), grant_id, str(action),
                         json.dumps(payload or {}, ensure_ascii=False), nonce, "pending", now))
        except Exception as exc:
            raise ValueError("nonce already used") from exc
        return {"id": cid, "status": "pending", "nonce": nonce}

def get(command_id: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM control_commands WHERE id=?", (str(command_id),))
        row = cur.fetchone()
        return dict(row) if row else None

def cancel(command_id: str, from_user_id: int) -> bool:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE control_commands SET status='cancelled', finished_at=? WHERE id=? AND from_user_id=? AND status IN ('pending','leased')",
                    (_now(), str(command_id), int(from_user_id)))
        return cur.rowcount > 0

def claim(device_id: str) -> dict | None:
    ensure_schema()
    now = _now()
    with db_cursor(commit=True) as cur:
        cur.execute("""SELECT * FROM control_commands WHERE device_id=? AND status='pending'
                       ORDER BY created_at LIMIT 1""", (str(device_id),))
        row = cur.fetchone()
        if not row: return None
        until = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() + LEASE_SECONDS))
        cur.execute("UPDATE control_commands SET status='leased', lease_until=? WHERE id=? AND status='pending'",
                    (until, row["id"]))
        item = dict(row); item.update({"status": "leased", "lease_until": until})
        return item

def result(command_id: str, status: str, result: dict | None = None) -> bool:
    ensure_schema()
    if status not in ("done", "failed"):
        raise ValueError("invalid status")
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE control_commands SET status=?, result=?, finished_at=? WHERE id=? AND status='leased'",
                    (status, json.dumps(result or {}, ensure_ascii=False), _now(), str(command_id)))
        return cur.rowcount > 0

def list_commands(device_id: str | None = None, limit: int = 50) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        if device_id:
            cur.execute("SELECT * FROM control_commands WHERE device_id=? ORDER BY created_at DESC LIMIT ?", (device_id, int(limit)))
        else:
            cur.execute("SELECT * FROM control_commands ORDER BY created_at DESC LIMIT ?", (int(limit),))
        return [dict(r) for r in cur.fetchall()]
