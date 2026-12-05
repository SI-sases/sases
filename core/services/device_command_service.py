"""Cross-device command channel: register devices, queue commands, return results."""
from __future__ import annotations
from datetime import datetime
from ..db import db_cursor


def ensure_schema():
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS user_devices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            device_id TEXT NOT NULL,
            name TEXT,
            device_type TEXT DEFAULT 'desktop',
            online INTEGER DEFAULT 1,
            last_seen TEXT,
            UNIQUE(user_id, device_id))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS device_commands (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            source_device TEXT,
            target_device TEXT NOT NULL,
            content TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            result TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL)""")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_device_cmd_target ON device_commands(user_id,target_device,status)")
        cur.execute("""CREATE TABLE IF NOT EXISTS device_command_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            command_id INTEGER,
            user_id INTEGER,
            event TEXT,
            detail TEXT,
            created_at TEXT NOT NULL)""")
    _ensure_columns()


def _event(cur, user_id, command_id, event, detail=""):
    try:
        cur.execute("INSERT INTO device_command_events(command_id,user_id,event,detail,created_at) VALUES(?,?,?,?,?)",
                    (int(command_id or 0), int(user_id or 0), str(event), str(detail or "")[:500], datetime.now().isoformat()))
    except Exception:
        pass


def _ensure_columns():
    with db_cursor() as cur:
        cols = {r[1] for r in cur.execute("PRAGMA table_info(device_commands)").fetchall()}
        for name in ("claimed_at", "finished_at", "progress"):
            if name not in cols:
                try:
                    cur.execute(f"ALTER TABLE device_commands ADD COLUMN {name} TEXT")
                except Exception:
                    pass
    return


def register(user_id: int, device_id: str, name: str = "", device_type: str = "desktop") -> dict:
    ensure_schema()
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        cur.execute("""INSERT INTO user_devices(user_id,device_id,name,device_type,online,last_seen)
                       VALUES(?,?,?,?,1,?)
                       ON CONFLICT(user_id,device_id) DO UPDATE SET name=excluded.name,
                       device_type=excluded.device_type,online=1,last_seen=excluded.last_seen""",
                    (int(user_id), str(device_id), name or device_id, device_type, now))
    return {"device_id": device_id, "name": name or device_id, "device_type": device_type, "online": True}


def heartbeat(user_id: int, device_id: str) -> dict:
    ensure_schema()
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE user_devices SET last_seen=?,online=1 WHERE user_id=? AND device_id=?",
                    (now, int(user_id), str(device_id)))
    return {"ok": True, "device_id": device_id, "last_seen": now}


def list_devices(user_id: int) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT device_id,name,device_type,online,last_seen FROM user_devices WHERE user_id=? ORDER BY last_seen DESC", (int(user_id),))
        rows = [dict(r) for r in cur.fetchall()]
    now = datetime.now()
    for r in rows:
        try:
            r["online"] = (now - datetime.fromisoformat(str(r.get("last_seen") or ""))).total_seconds() < 180
        except Exception:
            r["online"] = False
    return rows


def add_command(user_id: int, target_device: str, content: str, source_device: str = "") -> dict:
    ensure_schema()
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO device_commands(user_id,source_device,target_device,content,status,created_at,updated_at) "
                    "VALUES(?,?,?,?,'pending',?,?)",
                    (int(user_id), source_device, target_device, content, now, now))
        cid = cur.lastrowid
        _event(cur, user_id, cid, "queued", content)
    return {"id": cid, "target_device": target_device, "content": content, "status": "pending", "created_at": now}


def list_commands(user_id: int, target_device: str = "", status: str = "") -> list[dict]:
    ensure_schema()
    sql = "SELECT id,source_device,target_device,content,status,result,progress,created_at,updated_at FROM device_commands WHERE user_id=?"
    args = [int(user_id)]
    if target_device:
        sql += " AND target_device=?"; args.append(target_device)
    if status:
        sql += " AND status=?"; args.append(status)
    sql += " ORDER BY id ASC LIMIT 100"
    with db_cursor() as cur:
        cur.execute(sql, args)
        return [dict(r) for r in cur.fetchall()]


def claim(user_id: int, command_id: int, device_id: str) -> bool:
    ensure_schema()
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE device_commands SET status='running',updated_at=?,claimed_at=? "
                    "WHERE id=? AND user_id=? AND target_device=? AND status='pending'",
                    (now, now, int(command_id), int(user_id), device_id))
        if cur.rowcount:
            _event(cur, user_id, command_id, "claimed", device_id)
        return cur.rowcount > 0


def finish(user_id: int, command_id: int, status: str, result: str) -> bool:
    ensure_schema()
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE device_commands SET status=?,result=?,updated_at=?,finished_at=? WHERE id=? AND user_id=?",
                    (status, result[:8000], now, now, int(command_id), int(user_id)))
        return cur.rowcount > 0


def cancel(user_id: int, command_id: int) -> bool:
    ensure_schema()
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE device_commands SET status='cancelled',updated_at=?,finished_at=? "
                    "WHERE id=? AND user_id=? AND status IN ('pending','running')",
                    (now, now, int(command_id), int(user_id)))
        if cur.rowcount:
            _event(cur, user_id, command_id, str(status), str(result or "")[:300])
        if cur.rowcount:
            _event(cur, user_id, command_id, "cancelled", "")
        return cur.rowcount > 0


def set_progress(user_id: int, command_id: int, text: str) -> bool:
    ensure_schema()
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE device_commands SET progress=?,updated_at=? WHERE id=? AND user_id=? AND status IN ('pending','running')",
                    (str(text or "")[:500], now, int(command_id), int(user_id)))
        return cur.rowcount > 0


def list_events(user_id: int, command_id: int) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT id,command_id,event,detail,created_at FROM device_command_events WHERE user_id=? AND command_id=? ORDER BY id ASC",
                    (int(user_id), int(command_id)))
        return [dict(r) for r in cur.fetchall()]
