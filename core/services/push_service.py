"""Web Push subscription storage (delivery is added when VAPID is configured)."""
from __future__ import annotations
import time, uuid
from core.db import db_cursor

def ensure_schema():
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS push_subscriptions (
            id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, endpoint TEXT NOT NULL UNIQUE,
            p256dh TEXT, auth TEXT, created_at TEXT NOT NULL)""")

def subscribe(user_id: int, endpoint: str, p256dh: str = "", auth: str = "") -> dict:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM push_subscriptions WHERE endpoint=?", (endpoint,))
        row = cur.fetchone()
        if row:
            cur.execute("UPDATE push_subscriptions SET user_id=?, p256dh=?, auth=? WHERE id=?",
                        (int(user_id), p256dh, auth, row["id"]))
            return {"id": row["id"], "updated": True}
        sid = "push_" + uuid.uuid4().hex[:16]
        cur.execute("INSERT INTO push_subscriptions(id,user_id,endpoint,p256dh,auth,created_at) VALUES (?,?,?,?,?,?)",
                    (sid, int(user_id), endpoint, p256dh, auth, time.strftime("%Y-%m-%dT%H:%M:%S")))
        return {"id": sid, "updated": False}

def unsubscribe(user_id: int, endpoint: str) -> bool:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM push_subscriptions WHERE user_id=? AND endpoint=?", (int(user_id), endpoint))
        return cur.rowcount > 0

def list_for_user(user_id: int) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT id,endpoint,p256dh,auth,created_at FROM push_subscriptions WHERE user_id=? ORDER BY created_at DESC", (int(user_id),))
        return [dict(r) for r in cur.fetchall()]


def _key_dir():
    import os
    d = os.environ.get("SASES_PUSH_KEY_DIR") or os.path.join("data", "push")
    os.makedirs(d, exist_ok=True)
    return d


def ensure_keys() -> tuple[str, str]:
    import os, base64
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization
    d = _key_dir(); priv_path = os.path.join(d, "vapid_private.pem"); pub_path = os.path.join(d, "vapid_public.txt")
    if not os.path.isfile(priv_path):
        key = ec.generate_private_key(ec.SECP256R1())
        with open(priv_path, "wb") as f:
            f.write(key.private_bytes(serialization.Encoding.PEM,
                                      serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()))
        os.chmod(priv_path, 0o600)
    with open(priv_path, "rb") as f:
        key = serialization.load_pem_private_key(f.read(), password=None)
    pub = key.public_key().public_bytes(serialization.Encoding.X962,
                                        serialization.PublicFormat.UncompressedPoint)
    public = base64.urlsafe_b64encode(pub).rstrip(b"=").decode()
    if not os.path.isfile(pub_path):
        with open(pub_path, "w", encoding="utf-8") as f: f.write(public)
    return priv_path, public


def public_key() -> str:
    return ensure_keys()[1]


def send_to_user(user_id: int, title: str, body: str, url: str = "/static/app_shell.html") -> int:
    import json
    from pywebpush import webpush, WebPushException
    priv, _ = ensure_keys()
    sent = 0
    for sub in list_for_user(user_id):
        info = {"endpoint": sub["endpoint"], "keys": {"p256dh": sub.get("p256dh") or "", "auth": sub.get("auth") or ""}}
        try:
            webpush(subscription_info=info, data=json.dumps({"title": title, "body": body, "url": url}, ensure_ascii=False),
                    vapid_private_key=priv, vapid_claims={"sub": "mailto:admin@47-96-87-147.sslip.io"})
            sent += 1
        except WebPushException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", 0)
            print("[push] send failed endpoint=" + str(sub.get("endpoint"))[:80] + " status=" + str(status), flush=True)
            if status in (404, 410):
                unsubscribe(user_id, sub["endpoint"])
        except Exception as exc:
            print("[push] send error " + type(exc).__name__ + ": " + str(exc)[:300], flush=True)
    return sent
