from fastapi import Request
"""蜂群节点信息路由（阶段 1）"""
from fastapi import APIRouter, Header
from .. import config

router = APIRouter(prefix="/hive", tags=["hive"])


@router.get("/info")
def hive_info():
    return {
        "node_id": config.HIVE_NODE_ID or "unknown",
        "mode": config.HIVE_MODE,
        "peers": config.HIVE_PEERS,
        "version": "1.0"
    }


@router.get("/ping")
def hive_ping():
    return {"ok": True}


@router.post("/sync/message")
async def sync_message(body: dict):
    """接收 peer 的群消息，写本地影子群消息。global_msg_id 去重。"""
    from ..db import db_cursor
    from ..services import hive_event_service
    hive_event_service.record_sync('group_message', body)
    _gid = body.get('global_group_id')
    _msg_id = body.get('global_msg_id')
    _content = body.get('content')
    _sender_sases = body.get('sender_sases_id')
    _sender_agent = body.get('sender_agent_id')
    _origin = body.get('origin_node')
    if not _gid or not _msg_id or _content is None:
        return {'ok': False, 'error': 'missing params'}
    with db_cursor() as cur:
        cur.execute("SELECT id FROM group_messages WHERE global_msg_id=?", (_msg_id,))
        if cur.fetchone():
            return {'ok': True, 'skipped': True}
        cur.execute("SELECT id FROM groups WHERE global_group_id=?", (_gid,))
        _g = cur.fetchone()
        if not _g:
            return {'ok': False, 'error': 'group not found'}
        _local_gid = _g['id']
        _sender_uid = None
        if _sender_sases:
            cur.execute("SELECT id FROM users WHERE sases_id=?", (_sender_sases,))
            _u = cur.fetchone()
            if _u:
                _sender_uid = _u['id']
    try:
        with db_cursor(commit=True) as cur2:
            cur2.execute(
                "INSERT INTO group_messages (group_id, sender_id, sender_agent_id, content, global_msg_id, origin_node) VALUES (?, ?, ?, ?, ?, ?)",
                (_local_gid, _sender_uid, _sender_agent, _content, _msg_id, _origin)
            )
    except Exception as e:
        return {'ok': False, 'error': str(e)}
    try:
        from .ws_routes import broadcast_to_group
        await broadcast_to_group(_gid, {
            'type': 'message',
            'content': _content,
            'sender_sases_id': _sender_sases,
            'sender_agent_id': _sender_agent,
            'origin_node': _origin,
        })
    except Exception as _e:
        print('[ws] sync push failed:', _e)
    # 修复：这里原代码有个未定义的 _owner_uid 会导致崩溃，直接删掉
    return {'ok': True, 'created': True}


@router.post("/sync/member")
def sync_member(body: dict):
    """接收 peer 的成员邀请通知，写本地影子群成员"""
    from ..db import db_cursor
    from ..services import hive_event_service
    hive_event_service.record_sync('group_member', body)
    _gid = body.get('global_group_id')
    _sases_id = body.get('member_sases_id')
    _role = body.get('role') or 'member'
    if not _gid or not _sases_id:
        return {'ok': False, 'error': 'missing params'}
    with db_cursor() as cur:
        cur.execute("SELECT id FROM groups WHERE global_group_id=?", (_gid,))
        _g = cur.fetchone()
        if not _g:
            return {'ok': False, 'error': 'group not found locally'}
        _local_gid = _g['id']
        cur.execute("SELECT id FROM users WHERE sases_id=?", (_sases_id,))
        _u = cur.fetchone()
        if not _u:
            _shadow = "remote_" + str(_sases_id)[-6:]
            with db_cursor(commit=True) as _sc:
                _sc.execute("INSERT OR IGNORE INTO users (username,password_hash,sases_id,credits) VALUES(?, 'shadow', ?, 0)",
                            (_shadow, _sases_id))
            cur.execute("SELECT id FROM users WHERE sases_id=?", (_sases_id,))
            _u = cur.fetchone()
        if not _u:
            return {'ok': False, 'error': 'user not found locally'}
        _uid = _u['id']
        cur.execute("SELECT id FROM group_members WHERE group_id=? AND user_id=?", (_local_gid, _uid))
        if cur.fetchone():
            return {'ok': True, 'skipped': True}
    try:
        with db_cursor(commit=True) as cur2:
            cur2.execute("INSERT INTO group_members (group_id, user_id, role, user_sases_id) VALUES (?, ?, ?, ?)", (_local_gid, _uid, _role, _sases_id))
        return {'ok': True, 'created': True}
    except Exception as e:
        return {'ok': False, 'error': str(e)}


@router.post("/sync/member-remove")
def sync_member_remove(body: dict):
    """接收 peer 的成员移除通知"""
    from ..db import db_cursor
    from ..services import hive_event_service
    hive_event_service.record_sync('group_member_remove', body)
    _gid = body.get('global_group_id')
    _sases_id = body.get('member_sases_id')
    if not _gid or not _sases_id:
        return {'ok': False, 'error': 'missing params'}
    with db_cursor() as cur:
        cur.execute("SELECT id FROM groups WHERE global_group_id=?", (_gid,))
        _g = cur.fetchone()
        if not _g:
            return {'ok': False, 'error': 'group not found'}
        _local_gid = _g['id']
        cur.execute("SELECT id FROM users WHERE sases_id=?", (_sases_id,))
        _u = cur.fetchone()
        if not _u:
            return {'ok': True, 'skipped': True}
        _uid = _u['id']
    try:
        with db_cursor(commit=True) as cur2:
            cur2.execute("DELETE FROM group_members WHERE group_id=? AND user_id=?", (_local_gid, _uid))
        return {'ok': True, 'removed': True}
    except Exception as e:
        return {'ok': False, 'error': str(e)}


@router.post("/sync/group")
async def sync_group(body: dict):
    """接收 peer 的群创建通知，写本地影子群 + 写群主为成员"""
    from ..db import db_cursor
    from ..services import hive_event_service
    hive_event_service.record_sync('group', body)
    _gid = body.get('global_group_id')
    _origin = body.get('origin_node')
    _name = body.get('name') or '未命名群'
    _owner_sases = body.get('owner_sases_id')
    if not _gid:
        return {'ok': False, 'error': 'missing global_group_id'}
    with db_cursor() as cur:
        cur.execute("SELECT id FROM groups WHERE global_group_id=?", (_gid,))
        if cur.fetchone():
            return {'ok': True, 'skipped': True}
    _owner_uid = None
    if _owner_sases:
        with db_cursor() as cur2:
            cur2.execute("SELECT id FROM users WHERE sases_id=?", (_owner_sases,))
            _u = cur2.fetchone()
            if _u:
                _owner_uid = _u['id']
    try:
        with db_cursor(commit=True) as cur3:
            _oid = _owner_uid if _owner_uid else 1
            cur3.execute(
                "INSERT INTO groups (name, owner_id, mode, global_group_id, origin_node) VALUES (?, ?, 'normal', ?, ?)",
                (_name, _oid, _gid, _origin)
            )
            _local_gid = cur3.lastrowid
            if _owner_uid:
                cur3.execute(
                    "INSERT INTO group_members (group_id, user_id, role, origin_node, user_sases_id) VALUES (?, ?, 'owner', ?, ?)",
                    (_local_gid, _owner_uid, _origin, _owner_sases)
                )
        return {'ok': True, 'created': True, 'global_group_id': _gid, 'owner_added': _owner_uid is not None}
    except Exception as e:
        return {'ok': False, 'error': str(e)}


@router.get("/reconcile")
async def hive_reconcile():
    import httpx
    from .. import config
    from ..services import credit_ledger_service
    local = credit_ledger_service.ledger_totals().get("totals", {})
    out = []
    for peer in (config.HIVE_PEERS or []):
        try:
            r = httpx.get(peer.rstrip("/") + "/hive/ledger/summary", timeout=5, trust_env=False)
            remote = r.json().get("totals", {}) if r.status_code == 200 else {}
            keys = set(local) | set(remote)
            diff = {k: {"local": local.get(k, 0), "remote": remote.get(k, 0)}
                    for k in keys if abs(float(local.get(k, 0)) - float(remote.get(k, 0))) > 1e-6}
            out.append({"peer": peer, "ok": not diff, "diff": diff})
        except Exception as exc:
            out.append({"peer": peer, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
    return {"local": local, "peers": out}


@router.get("/ledger/summary")
def hive_ledger_summary():
    from ..services import credit_ledger_service
    return credit_ledger_service.ledger_totals()


@router.get("/events")
def hive_events(limit: int = 100, aggregate_type: str = "", aggregate_id: str = ""):
    from ..services import hive_event_service
    return {"events": hive_event_service.list_events(limit, aggregate_type, aggregate_id)}


@router.get("/events/{event_id}")
def hive_event_detail(event_id: str):
    from ..services import hive_event_service
    event = hive_event_service.get_event(event_id)
    return {"event": event}


@router.get("/dead-letters")
def hive_dead_letters(limit: int = 100):
    from ..services import hive_event_service
    return {"dead_letters": hive_event_service.dead_letters(limit)}


@router.post("/dead-letters/{event_id}/replay")
def hive_dead_letter_replay(event_id: str):
    from ..services import hive_event_service
    return {"ok": hive_event_service.replay_dead(event_id)}


@router.get("/transfer-status")
def hive_transfer_status(tx_id: str):
    from ..db import db_cursor
    with db_cursor() as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS cross_transfer_inbox (tx_id TEXT PRIMARY KEY, created_at TEXT)")
        cur.execute("SELECT tx_id FROM cross_transfer_inbox WHERE tx_id=?", (str(tx_id),))
        return {"tx_id": str(tx_id), "applied": cur.fetchone() is not None}


@router.post("/sync/group-dismiss")
def sync_group_dismiss(body: dict):
    from ..db import db_cursor
    _gid = str(body.get("global_group_id") or "")
    if not _gid:
        return {"ok": False, "error": "missing global_group_id"}
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM groups WHERE global_group_id=?", (_gid,))
        g = cur.fetchone()
        if g:
            cur.execute("DELETE FROM group_messages WHERE group_id=?", (g["id"],))
            cur.execute("DELETE FROM group_members WHERE group_id=?", (g["id"],))
            cur.execute("DELETE FROM groups WHERE id=?", (g["id"],))
    return {"ok": True, "dismissed": bool(g)}


@router.post("/alerts")
async def hive_alert(body: dict):
    from ..services import hive_alert_service
    return hive_alert_service.record("webhook", body)


@router.get("/alerts")
def hive_alerts(limit: int = 100):
    from ..services import hive_alert_service
    return {"alerts": hive_alert_service.list_alerts(limit)}


@router.get("/fence")
def hive_fence():
    from ..hive import fencing
    return fencing.state()


@router.post("/fence/sync")
def hive_fence_sync(body: dict, authorization: str = Header("")):
    from ..hive.config import HIVE_TOKEN as _hive_token
    if _hive_token and authorization != f"Bearer {_hive_token}":
        return {"ok": False, "error": "invalid hive token"}
    from ..hive import fencing
    return fencing.apply_state(str(body.get("leader_id") or ""), int(body.get("epoch") or 0),
                               str(body.get("lease_until") or ""))


@router.post("/fence/acquire")
def hive_fence_acquire(body: dict):
    from ..hive import fencing
    from .. import config
    from ..hive.config import HIVE_TOKEN as _hive_token
    res = fencing.acquire(config.HIVE_NODE_ID, int(body.get("ttl_seconds") or 30))
    if res.get("ok"):
        import httpx
        for peer in (config.HIVE_PEERS or []):
            for _attempt in range(3):
                try:
                    _r = httpx.post(peer.rstrip("/") + "/hive/fence/sync", json=res,
                                    headers={"Authorization": "Bearer " + _hive_token}, timeout=3, trust_env=False)
                    if _r.status_code == 200:
                        break
                except Exception:
                    import time
                    time.sleep(0.2)
    return res


@router.post("/fence/step-down")
def hive_fence_step_down():
    from ..hive import fencing
    from .. import config
    from ..hive.config import HIVE_TOKEN as _hive_token
    res = fencing.step_down(config.HIVE_NODE_ID)
    import httpx
    for peer in (config.HIVE_PEERS or []):
        for _attempt in range(3):
            try:
                _r = httpx.post(peer.rstrip("/") + "/hive/fence/sync", json={"leader_id": "", "epoch": 0, "lease_until": ""},
                                headers={"Authorization": "Bearer " + _hive_token}, timeout=3, trust_env=False)
                if _r.status_code == 200:
                    break
            except Exception:
                import time
                time.sleep(0.2)
    return res


@router.get("/resolve")
def hive_resolve(sases_id: str):
    from ..db import db_cursor
    from .. import config
    with db_cursor() as cur:
        cur.execute("SELECT id FROM users WHERE sases_id=?", (str(sases_id),))
        return {"sases_id": str(sases_id), "exists": cur.fetchone() is not None,
                "node_id": config.HIVE_NODE_ID}


@router.get("/status")
def hive_event_status():
    from ..services import hive_event_service
    return hive_event_service.stats()


@router.post("/sync/event")
async def sync_event(body: dict):
    """Receive a generic event and dispatch it to the matching legacy handler."""
    from ..services import hive_event_service
    recorded = hive_event_service.record_event(body)
    if not recorded.get("ok"):
        return recorded
    payload = body.get("payload") if isinstance(body.get("payload"), dict) else {}
    kind = str(body.get("aggregate_type") or "")
    import inspect
    handler = None
    if kind == "group_message":
        handler = sync_message(payload)
    elif kind == "group":
        handler = sync_group(payload)
    elif kind == "group_member":
        handler = sync_member(payload)
    elif kind == "group_member_remove":
        handler = sync_member_remove(payload)
    elif kind == "group_dismiss":
        handler = sync_group_dismiss(payload)
    elif kind == "friend_message":
        handler = sync_friend_message(payload)
    elif kind == "friend_request":
        handler = sync_friend_request(payload)
    elif kind == "friend_accept":
        handler = sync_accept_friend(payload)
    elif kind == "source_credit":
        handler = sync_source_credit(payload)
    elif kind == "credit_transfer":
        handler = sync_transfer(payload)
    elif kind == "credit_transfer_ack":
        handler = sync_transfer_ack(payload)
    elif kind == "node_manifest":
        handler = sync_node_manifest(payload)
    elif kind in ("group_task", "group_task_submission", "group_task_result", "group_task_status"):
        from .hive_task_routes import sync_task, sync_submission, sync_task_result, sync_task_status
        handler = {"group_task": sync_task, "group_task_submission": sync_submission,
                   "group_task_result": sync_task_result, "group_task_status": sync_task_status}[kind](payload)
    if inspect.isawaitable(handler):
        handler = await handler
    return {**recorded, "dispatched": kind, "result": handler}


@router.post("/sync/node-manifest")
def sync_node_manifest(body: dict):
    from ..services import node_workspace_service
    try:
        return node_workspace_service.apply_manifest(body)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@router.post("/sync/source-credit")
def sync_source_credit(body: dict):
    """Receive an idempotent source-credit accrual from a peer."""
    from ..services import source_credit_service, hive_event_service
    hive_event_service.record_sync('source_credit', body)
    try:
        return source_credit_service.apply_remote(
            int(body.get("user_id") or 0),
            str(body.get("request_id") or ""),
            int(body.get("tokens") or 0),
            int(body.get("reward") or 0),
            str(body.get("origin_node") or ""),
            str(body.get("sases_id") or ""),
        )
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@router.post("/relay")
async def hive_relay(request: Request):
    import asyncio
    try:
        body = await request.json()
        from ..db import db_cursor
        import datetime
        from ..broadcast.ws_hub import broadcast_to_user
        target_sases_id = body.get("target_sases_id")
        sender_sases_id = body.get("sender_sases_id")
        content = body.get("content", "")
        sender_agent_id = body.get("sender_agent_id")
        msg_type = body.get("msg_type", "standard")
        
        with db_cursor() as cur:
            cur.execute("SELECT id FROM users WHERE sases_id=?", (target_sases_id,))
            u = cur.fetchone()
            if not u:
                return {"success": False, "error": "user not found"}
            uid = u["id"]
            cur.execute("SELECT id FROM conversations WHERE user_id=? AND target_user_id=? LIMIT 1", (uid, sender_sases_id))
            conv = cur.fetchone()
            if not conv:
                cur.execute("INSERT INTO conversations (user_id, target_user_id, title, updated_at) VALUES (?, ?, ?, ?)", (uid, sender_sases_id, f"好友 {sender_sases_id}", datetime.datetime.now().isoformat()))
                conv_id = cur.lastrowid
            else:
                conv_id = conv["id"]
                cur.execute("UPDATE conversations SET updated_at=? WHERE id=?", (datetime.datetime.now().isoformat(), conv_id))
            
            cur.execute("INSERT INTO messages (conversation_id, sender, content, sender_agent_id, msg_type) VALUES (?, 'friend', ?, ?, ?)", (conv_id, content, sender_agent_id, msg_type))
            msg_id = cur.lastrowid
            
        asyncio.create_task(broadcast_to_user(uid, {"type": "sases_new_message", "message": {"id": msg_id, "sender": "friend", "content": content, "msg_type": msg_type, "conversation_id": conv_id}}))
        return {"success": True}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/sync/friend_message")
async def sync_friend_message(body: dict):
    from ..db import db_cursor
    from ..services import hive_event_service
    hive_event_service.record_sync('friend_message', body)
    from ..broadcast.ws_hub import broadcast_to_user
    import json
    
    target_sases_id = body.get("target_sases_id")
    content = body.get("content")
    sender_sases_id = body.get("sender_sases_id", "unknown")
    sender_agent_id = body.get("sender_agent_id")
    msg_type = body.get("msg_type", "standard")
    attachments = body.get("attachments")
    _att_str = json.dumps(attachments) if attachments else None

    with db_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM users WHERE sases_id=?", (target_sases_id,))
        target_row = cur.fetchone()
        if not target_row: return {"status": "error", "msg": "Target not found"}
        target_uid = target_row["id"]
        
        cur.execute("SELECT id FROM users WHERE sases_id=?", (sender_sases_id,))
        sender_row = cur.fetchone()
        if not sender_row:
            cur.execute("INSERT INTO users (username, password_hash, sases_id, credits) VALUES (?, 'shadow', ?, 0)", (f"remote_{sender_sases_id[-6:]}", sender_sases_id))
            sender_uid = cur.lastrowid
        else:
            sender_uid = sender_row["id"]

        cur.execute("SELECT id FROM conversations WHERE user_id=? AND target_user_id=? AND is_friend_chat=1", (target_uid, sender_uid))
        conv = cur.fetchone()
        if not conv:
            cur.execute("INSERT INTO conversations (user_id, target_user_id, title, is_friend_chat) VALUES (?, ?, ?, 1)", (target_uid, sender_uid, f"与 {sender_sases_id[-6:]} 聊天"))
            conv_id = cur.lastrowid
        else:
            conv_id = conv["id"]
            
        cur.execute("INSERT INTO messages (conversation_id, sender, content, sender_agent_id, msg_type, attachments) VALUES (?, 'friend', ?, ?, ?, ?)", (conv_id, content, sender_agent_id, msg_type, _att_str))
        msg_id = cur.lastrowid
        cur.execute("UPDATE conversations SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (conv_id,))
        
        try:
            await broadcast_to_user(target_uid, {"type": "sases_new_message", "message_id": msg_id, "conversation_id": conv_id, "sender": "friend", "content": content, "sender_agent_id": sender_agent_id, "msg_type": msg_type, "attachments": attachments})
        except Exception as e:
            print(f"[sync_friend_message] WS 广播失败: {e}")
            
    return {"status": "ok", "msg_id": msg_id}


@router.post("/sync/friend_request")
async def sync_friend_request(body: dict):
    from ..db import db_cursor
    from ..services import hive_event_service
    hive_event_service.record_sync('friend_request', body)
    from ..broadcast.ws_hub import broadcast_to_user
    
    target_sases_id = body.get("target_sases_id")
    sender_sases_id = body.get("sender_sases_id")
    
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM users WHERE sases_id=?", (target_sases_id,))
        target_row = cur.fetchone()
        if not target_row: return {"status": "error", "msg": "Target not found"}
        target_uid = target_row["id"]
        
        cur.execute("SELECT id FROM users WHERE sases_id=?", (sender_sases_id,))
        sender_row = cur.fetchone()
        if not sender_row:
            shadow_username = "remote_" + str(sender_sases_id)[-6:]
            cur.execute("INSERT INTO users (username, password_hash, sases_id, credits) VALUES (?, 'shadow', ?, 0)", (shadow_username, sender_sases_id))
            sender_uid = cur.lastrowid
        else:
            sender_uid = sender_row["id"]
            
        # 修复：处理已存在的请求，防止 req_id 未定义引发 500 崩溃
        cur.execute("SELECT id FROM agent_friendships WHERE user_id=? AND target_user_id=?", (sender_uid, target_uid))
        existing = cur.fetchone()
        if existing:
            req_id = existing["id"]
        else:
            cur.execute("INSERT INTO agent_friendships (user_id, friend_agent_id, target_user_id, status, friend_mode) VALUES (?, 'dummy', ?, 'pending', 'normal')", (sender_uid, target_uid))
            req_id = cur.lastrowid
            try:
                await broadcast_to_user(target_uid, {"type": "new_friend_request"})
            except Exception: pass
            
    return {"status": "ok", "req_id": req_id}


@router.get("/sync/pull_messages")
async def pull_messages(sases_id: str):
    from ..db import db_cursor
    with db_cursor(commit=True) as cur:
        cur.execute('''
            SELECT m.id, m.content, m.sender_agent_id, m.msg_type, m.attachments, m.created_at,
                   u.sases_id as sender_sases
            FROM messages m
            JOIN conversations c ON m.conversation_id = c.id
            JOIN users u ON c.target_user_id = u.id
            WHERE c.user_id = (SELECT id FROM users WHERE sases_id=?) 
              AND m.sender = 'friend'
              AND m.id > COALESCE((SELECT last_pulled_id FROM users WHERE sases_id=?), 0)
        ''', (sases_id, sases_id))
        msgs = cur.fetchall()
        
        if msgs:
            max_id = max(m["id"] for m in msgs)
            cur.execute("UPDATE users SET last_pulled_id=? WHERE sases_id=?", (max_id, sases_id))
            
        return {"messages": [dict(m) for m in msgs]}


@router.get("/sync/pull_group_messages")
async def pull_group_messages(sases_id: str):
    from ..db import db_cursor
    with db_cursor(commit=True) as cur:
        # 查询发给该用户所在群的新消息
        cur.execute('''
            SELECT m.id, m.group_id, m.content, m.sender_agent_id, m.msg_type, m.attachments, m.created_at,
                   u.sases_id as sender_sases, g.global_group_id
            FROM group_messages m
            JOIN groups g ON m.group_id = g.id
            JOIN users u ON m.sender_id = u.id
            WHERE m.group_id IN (
                SELECT group_id FROM group_members WHERE user_id = (SELECT id FROM users WHERE sases_id=?)
            )
            AND m.id > COALESCE((SELECT last_pulled_group_id FROM users WHERE sases_id=?), 0)
        ''', (sases_id, sases_id))
        msgs = cur.fetchall()

        if msgs:
            max_id = max(m["id"] for m in msgs)
            cur.execute("UPDATE users SET last_pulled_group_id=? WHERE sases_id=?", (max_id, sases_id))

        return {"messages": [dict(m) for m in msgs]}


@router.post("/register")
def hive_register(body: dict, authorization: str = Header("")):
    from ..hive.config import HIVE_TOKEN as _hive_token
    if _hive_token and authorization != f"Bearer {_hive_token}":
        return {"ok": False, "error": "invalid hive token"}
    from ..node import identity
    from ..node.registry import upsert_node, list_nodes
    node_id = str(body.get("node_id") or "")
    url = str(body.get("url") or "").rstrip("/")
    role = str(body.get("role") or "slave")
    public_key = str(body.get("public_key") or "")
    signature = str(body.get("signature") or "")
    if not node_id or not url or not public_key or not signature:
        return {"ok": False, "error": "missing fields"}
    msg = f"{node_id}:{url}:{role}"
    if not identity.verify(public_key, signature, msg):
        return {"ok": False, "error": "bad signature"}
    upsert_node(node_id, public_key, url, role)
    return {"ok": True, "nodes": list_nodes()}


@router.post("/sync/register")
async def sync_register(body: dict):
    """接收来自本地客户端的跨节点注册信息"""
    from ..db import db_cursor
    _username = body.get('username')
    _password_hash = body.get('password_hash')
    _sases_id = body.get('sases_id')
    if not _username or not _sases_id:
        return {"ok": False, "error": "missing params"}
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM users WHERE username=?", (_username,))
        if cur.fetchone():
            return {"ok": True, "skipped": True}
        cur.execute(
            "INSERT INTO users (username, password_hash, sases_id) VALUES (?, ?, ?)",
            (_username, _password_hash, _sases_id)
        )
        print(f"[跨网注册] 成功同步云端账号: {_username} ({_sases_id})")
    return {"ok": True}


@router.get("/sync/pull_friend_requests")
async def pull_friend_requests(sases_id: str):
    """供本地客户端轮询拉取发给自己的好友请求"""
    from ..db import db_cursor
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM users WHERE sases_id=?", (sases_id,))
        target_row = cur.fetchone()
        if not target_row:
            return {"requests": []}
        target_uid = target_row["id"]

        cur.execute("""
            SELECT af.id as req_id, u.sases_id as sender_sases, u.username as sender_name
            FROM agent_friendships af
            JOIN users u ON af.user_id = u.id
            WHERE af.target_user_id = ? AND af.status = 'pending'
        """, (target_uid,))
        reqs = cur.fetchall()

        if reqs:
            req_ids = [r["req_id"] for r in reqs]
            placeholders = ','.join('?' for _ in req_ids)
            cur.execute(f"UPDATE agent_friendships SET status='pulled' WHERE id IN ({placeholders})", req_ids)

        return {"requests": [dict(r) for r in reqs]}


@router.post("/sync/accept_friend")
async def sync_accept_friend(body: dict):
    from ..db import db_cursor
    from ..services import hive_event_service
    hive_event_service.record_sync('friend_accept', body)
    _sender = body.get("sender_sases_id")
    _target = body.get("target_sases_id")
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM users WHERE sases_id=?", (_sender,))
        s_row = cur.fetchone()
        cur.execute("SELECT id FROM users WHERE sases_id=?", (_target,))
        t_row = cur.fetchone()
        if s_row and t_row:
            cur.execute("UPDATE agent_friendships SET status='accepted' WHERE user_id=? AND target_user_id=?", (s_row["id"], t_row["id"]))
            cur.execute("INSERT INTO agent_friendships (user_id, friend_agent_id, target_user_id, status) SELECT ?, 'dummy', ?, 'accepted' WHERE NOT EXISTS (SELECT 1 FROM agent_friendships WHERE user_id=? AND target_user_id=?)", (t_row["id"], s_row["id"], t_row["id"], s_row["id"]))
    return {"status": "ok"}


@router.get("/sync/pull_friend_status")
async def pull_friend_status(sases_id: str):
    """供本地客户端轮询，拉取最新的好友关系状态"""
    from ..db import db_cursor
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM users WHERE sases_id=?", (sases_id,))
        target_row = cur.fetchone()
        if not target_row: return {"friends": []}
        target_uid = target_row["id"]

        # 查所有跟我有关，且已经被同意的好友关系
        cur.execute("""
            SELECT u.sases_id as friend_sases, u.username as friend_name
            FROM agent_friendships af
            JOIN users u ON af.user_id = u.id
            WHERE af.target_user_id = ? AND af.status = 'accepted'
        """, (target_uid,))
        friends = cur.fetchall()
        return {"friends": [dict(f) for f in friends]}


@router.post("/sync/transfer-ack")
async def sync_transfer_ack(body: dict):
    from ..services import cross_node_transfer_service
    tx_id = str(body.get("tx_id") or "")
    if not tx_id:
        return {"status": "error", "msg": "missing tx_id"}
    return cross_node_transfer_service.ack(tx_id)


@router.post("/sync/transfer")
async def sync_transfer(body: dict):
    """接收 peer 转账。idempotency_key 去重。自动创建影子用户。"""
    from ..db import db_cursor
    from ..services import hive_event_service
    hive_event_service.record_sync('credit_transfer', body)
    from ..broadcast.ws_hub import broadcast_to_user
    from .. import credit_protocol
    from datetime import datetime
    _idem = body.get("idempotency_key")
    _ss = body.get("sender_sases_id")
    _ts = body.get("target_sases_id")
    _amt = body.get("amount")
    _ct = body.get("credit_type", "credits")
    _msg = body.get("message", "")
    _proto = body.get("credit_protocol")

    if not credit_protocol.accepted(_proto):
        return {"status": "error", "msg": "credit protocol mismatch",
                "expected": credit_protocol.PROTOCOL}

    if not _idem or not _ss or not _ts or _amt is None:
        return {"status": "error", "msg": "missing params"}
    if _amt <= 0:
        return {"status": "error", "msg": "amount must be positive"}
    if _ct not in ("credits", "compute"):
        return {"status": "error", "msg": "invalid credit_type"}
    if body.get("tx_id"):
        from .. import config as _hive_cfg
        _target_node = str(body.get("target_node") or "")
        if _target_node and str(_hive_cfg.HIVE_NODE_ID) != _target_node:
            return {"status": "ignored", "reason": "not target node", "tx_id": str(body.get("tx_id"))}
        tx_id = str(body.get("tx_id"))
        _created = str(body.get("created_at") or "")
        if _created:
            try:
                from datetime import datetime as _dt, timedelta as _td
                if _dt.now() - _dt.fromisoformat(_created) > _td(minutes=15):
                    return {"status": "expired", "tx_id": tx_id, "reason": "transfer event too old"}
            except Exception:
                pass
        from ..services import credit_ledger_service as _ledger
        import sqlite3 as _sqlite3
        _duplicate = False
        with db_cursor(commit=True) as cur:
            cur.execute("CREATE TABLE IF NOT EXISTS cross_transfer_inbox (tx_id TEXT PRIMARY KEY, created_at TEXT)")
            try:
                cur.execute("INSERT INTO cross_transfer_inbox(tx_id,created_at) VALUES(?,?)", (tx_id, datetime.now().isoformat()))
            except _sqlite3.IntegrityError:
                _duplicate = True
            if not _duplicate:
                cur.execute("SELECT id FROM users WHERE sases_id=?", (_ts,))
                _u = cur.fetchone()
                if not _u:
                    cur.execute("INSERT OR IGNORE INTO users (username,password_hash,sases_id,credits) VALUES(?, 'shadow', ?, 0)",
                                ("remote_" + str(_ts)[-6:], _ts))
                    cur.execute("SELECT id FROM users WHERE sases_id=?", (_ts,))
                    _u = cur.fetchone()
                if not _u:
                    return {"status": "error", "msg": "target not found"}
                _uid = _u["id"]
                _ledger.ensure_user_account_cur(cur, _uid)
                _ledger.post_transfer_cur(cur, "mint:transfer", "user:" + str(_uid), float(_amt),
                                          "cross_transfer", tx_id, tx_id + ":recv")
                _ledger.sync_user_projection_cur(cur, _uid)
        ack_env = {"event_id": "credit_transfer_ack:" + tx_id,
                   "idempotency_key": "credit_transfer_ack:" + tx_id, "origin_node": _ts,
                   "aggregate_type": "credit_transfer_ack", "aggregate_id": tx_id, "sequence": 0,
                   "payload": {"tx_id": tx_id, "sender_sases_id": _ss, "target_sases_id": _ts}}
        reply = str(body.get("reply_url") or "").rstrip("/")
        if reply.startswith(("http://", "https://")):
            try:
                import httpx
                async with httpx.AsyncClient(timeout=5, trust_env=False) as _cl:
                    _r = await _cl.post(reply + "/hive/sync/event", json=ack_env)
                    if 200 <= _r.status_code < 300:
                        return {"status": "ok", "tx_id": tx_id, "credited": 0 if _duplicate else float(_amt), "ack": "direct", "duplicate": _duplicate}
            except Exception as _e:
                print("[sync_transfer] direct ack failed: " + str(_e))
        try:
            hive_event_service.enqueue(ack_env)
        except Exception as _e:
            print("[sync_transfer] ack enqueue failed: " + str(_e))
        return {"status": "ok", "tx_id": tx_id, "credited": 0 if _duplicate else float(_amt), "ack": "outbox", "duplicate": _duplicate}
    if _ss == _ts:
        return {"status": "error", "msg": "cannot transfer to self"}

    with db_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM transactions WHERE idempotency_key=?", (_idem,))
        _exist = cur.fetchone()
        if _exist:
            return {"status": "ok", "skipped": True, "tx_id": _exist["id"]}
        try:
            cur.execute("INSERT INTO sync_received (idempotency_key, received_at) VALUES (?, ?)", (_idem, datetime.now().isoformat()))
        except Exception as e:
            return {"status": "error", "msg": "Duplicate key locked"}

        cur.execute("SELECT id FROM transactions WHERE idempotency_key=?", (_idem,))
        _exist = cur.fetchone()
        if _exist:
            return {"status": "ok", "skipped": True, "tx_id": _exist["id"]}
        cur.execute("SELECT id FROM users WHERE sases_id=?", (_ts,))
        _t = cur.fetchone()
        if _t:
            _tuid = _t["id"]
        else:
            cur.execute("INSERT INTO users (username, password_hash, sases_id, credits) VALUES (?, 'shadow', ?, 0)", ("remote_"+_ts[-6:], _ts))
            _tuid = cur.lastrowid
        cur.execute("SELECT id FROM users WHERE sases_id=?", (_ss,))
        _s = cur.fetchone()
        if _s:
            _suid = _s["id"]
        else:
            cur.execute("INSERT INTO users (username, password_hash, sases_id, credits) VALUES (?, 'shadow', ?, 0)", ("remote_"+_ss[-6:], _ss))
            _suid = cur.lastrowid

        if _ct == "compute":
            cur.execute("SELECT balance FROM user_compute_balance WHERE user_id=?", (_suid,))
            _b = cur.fetchone()
            if not _b or _b["balance"] < _amt:
                return {"status": "error", "msg": "insufficient compute"}
            cur.execute("UPDATE user_compute_balance SET balance = balance - ? WHERE user_id=?", (_amt, _suid))
            cur.execute("INSERT INTO user_compute_balance (user_id, balance) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET balance = balance + ?", (_tuid, _amt, _amt))
        else:
            from ..services import credit_ledger_service as _ledger
            _ledger.ensure_user_account_cur(cur, _suid)
            _ledger.ensure_user_account_cur(cur, _tuid)
            _ledger.post_transfer_cur(cur, "user:" + str(_suid), "user:" + str(_tuid), float(_amt),
                                      "hive_transfer", _idem, _idem)
            _ledger.sync_user_projection_cur(cur, _suid)
            _ledger.sync_user_projection_cur(cur, _tuid)

        cur.execute("INSERT INTO transactions (sender_id, receiver_id, amount, tx_type, status, message, completed_at, credit_type, idempotency_key, receiver_node_id) VALUES (?, ?, ?, 'transfer', 'completed', ?, ?, ?, ?, 'cloud')", (_suid, _tuid, _amt, _msg, datetime.now().isoformat(), _ct, _idem))
        _tx = cur.lastrowid
    try:
        await broadcast_to_user(_tuid, {"type": "balance_update", "reason": "transfer_in", "amount": _amt, "credit_type": _ct, "tx_id": _tx})
        await broadcast_to_user(_suid, {"type": "balance_update", "reason": "transfer_out", "amount": _amt, "credit_type": _ct, "tx_id": _tx})
    except Exception as _e:
        print("[sync_transfer] WS 广播失败: " + str(_e))
    try:
        with db_cursor(commit=True) as cur_msg:
            cur_msg.execute("SELECT id FROM conversations WHERE user_id=? AND is_friend_chat=1 LIMIT 1", (_tuid,))
            conv = cur_msg.fetchone()
            if conv:
                _payload = {"tx_id": _tx, "amount": _amt, "credit_type": _ct, "message": _msg or "转账"}
                import json as _json
                msg_content = "[TRANSFER]:" + _json.dumps(_payload, ensure_ascii=False)
                cur_msg.execute("INSERT INTO messages (conversation_id, sender, content, created_at) VALUES (?, 'friend', ?, datetime('now', 'localtime'))", (conv["id"], msg_content))
    except Exception as e:
        print("[sync_transfer] write msg error:", e)
    return {"status": "ok", "tx_id": _tx, "created": True}


@router.get("/ledger/snapshot")
def hive_ledger_snapshot():
    from ..db import db_cursor
    from ..ledger.ledger import get_full_ledger
    with db_cursor() as cur:
        cur.execute("SELECT COALESCE(MAX(seq),0) FROM credit_ledger")
        seq = int(cur.fetchone()[0] or 0)
    return {"node_id": config.HIVE_NODE_ID or "unknown", "seq": seq, "ledger": get_full_ledger()}


@router.get("/ledger/events")
def hive_ledger_events(after_seq: int = 0, limit: int = 500):
    from ..db import db_cursor
    limit = max(1, min(int(limit or 500), 2000))
    with db_cursor() as cur:
        cur.execute("SELECT id,transaction_id,idempotency_key,business_type,business_id,from_account,"
                    "to_account,amount,asset_type,detail,created_at,seq,prev_hash,hash "
                    "FROM credit_ledger WHERE seq > ? ORDER BY seq LIMIT ?", (int(after_seq), limit))
        rows = [dict(r) for r in cur.fetchall()]
    return {"node_id": config.HIVE_NODE_ID or "unknown", "events": rows,
            "next_seq": (rows[-1]["seq"] if rows else int(after_seq))}


@router.get("/sync/health")
def hive_sync_health():
    from ..ledger.sync import get_sync_health
    from ..hive.config import HIVE_ROLE
    return {"role": HIVE_ROLE, "sync": get_sync_health()}


@router.get("/standby/download")
def hive_standby_download(authorization: str = Header("")):
    import os
    from fastapi import HTTPException
    from fastapi.responses import FileResponse
    expected = os.environ.get("HIVE_TOKEN", "")
    if expected and authorization != "Bearer " + expected:
        raise HTTPException(status_code=401, detail="invalid hive token")
    path = os.environ.get("SASES_STANDBY_DB", "/root/sases_backups/standby/users.db")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="standby backup not found")
    return FileResponse(path, filename="users.db", media_type="application/octet-stream")
