"""Device owner -> grantee permissions (A controls B, revocable)."""
from __future__ import annotations

import time
from core.db import db_cursor

PERMS = {"control", "view", "feedback"}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS device_grants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                owner_user_id INTEGER NOT NULL,
                grantee_user_id INTEGER NOT NULL,
                permissions TEXT NOT NULL DEFAULT 'view',
                status TEXT NOT NULL DEFAULT 'active',
                expires_at TEXT,
                created_at TEXT NOT NULL,
                revoked_at TEXT,
                UNIQUE(device_id, grantee_user_id)
            )
            """
        )


def _owns(owner_user_id: int, device_id: str) -> bool:
    with db_cursor() as cur:
        cur.execute(
            "SELECT 1 FROM device_bindings WHERE user_id=? AND device_fingerprint=? LIMIT 1",
            (int(owner_user_id), str(device_id)),
        )
        return cur.fetchone() is not None


def grant(owner_user_id: int, device_id: str, grantee_user_id: int,
          permissions: list[str] | None = None, expires_at: str | None = None) -> dict:
    ensure_schema()
    if int(owner_user_id) == int(grantee_user_id):
        raise ValueError("cannot grant to self")
    if not _owns(owner_user_id, device_id):
        raise PermissionError("device not owned")
    perms = sorted({str(p) for p in (permissions or ["view"])})
    if not perms or any(p not in PERMS for p in perms):
        raise ValueError("invalid permissions")
    now = _now()
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO device_grants(device_id,owner_user_id,grantee_user_id,permissions,status,expires_at,created_at) "
            "VALUES (?,?,?,?, 'active', ?, ?) "
            "ON CONFLICT(device_id,grantee_user_id) DO UPDATE SET permissions=excluded.permissions, "
            "status='active', expires_at=excluded.expires_at, revoked_at=NULL",
            (str(device_id), int(owner_user_id), int(grantee_user_id), ",".join(perms), expires_at, now),
        )
        cur.execute("SELECT * FROM device_grants WHERE device_id=? AND grantee_user_id=?",
                    (str(device_id), int(grantee_user_id)))
        return dict(cur.fetchone())


def revoke(owner_user_id: int, grant_id: int) -> bool:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute(
            "UPDATE device_grants SET status='revoked', revoked_at=? "
            "WHERE id=? AND owner_user_id=? AND status='active'",
            (_now(), int(grant_id), int(owner_user_id)),
        )
        return cur.rowcount > 0


def list_for_owner(owner_user_id: int) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM device_grants WHERE owner_user_id=? ORDER BY id DESC", (int(owner_user_id),))
        return [dict(r) for r in cur.fetchall()]


def allowed(grantee_user_id: int, device_id: str, permission: str) -> bool:
    ensure_schema()
    now = _now()
    with db_cursor() as cur:
        cur.execute(
            "SELECT permissions,expires_at FROM device_grants "
            "WHERE device_id=? AND grantee_user_id=? AND status='active'",
            (str(device_id), int(grantee_user_id)),
        )
        row = cur.fetchone()
    if not row:
        return False
    if row["expires_at"] and str(row["expires_at"]) < now:
        return False
    return permission in {p.strip() for p in str(row["permissions"] or "").split(",")}
