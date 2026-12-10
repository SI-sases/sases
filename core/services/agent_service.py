import uuid
# core/services/agent_service.py
from ..db import db_cursor
from . import credit_ledger_service as _ledger

def list_my_agents(user_id: int):
    agents = []
    with db_cursor() as cur:
        cur.execute("""
            SELECT id, model_type, name, provider, node_url, model_name, capabilities, is_shared, visibility, price
            FROM model_configs
            WHERE user_id=?
            ORDER BY created_at DESC
        """, (user_id,))
        rows = cur.fetchall()
        
        for row in rows:
            agent_type = "local" if row["model_type"] == "local" else "api"
            capability = row["capabilities"] or ("本地模型" if agent_type == "local" else "云端模型")
            detail = f"{row['model_name']} @ {row['node_url']}" if agent_type == "local" else f"{row['provider']}"
            agents.append({
                "agent_id": row["id"],
                "name": row["name"],
                "type": agent_type,
                "capability": capability,
                "detail": detail,
                "is_shared": row["is_shared"],
                "visibility": row["visibility"],
                "price": row["price"]
            })
            
        _has_sases_assistant = any((a.get("agent_id") or "").startswith("sases_assistant") for a in agents)
        if not _has_sases_assistant:
            agents.insert(0, {
                "agent_id": f"sases_assistant_{user_id}",
                "name": "SASES 助手",
                "type": "api",
                "capability": "知识库导入 / 项目管理 / 系统对话",
                "detail": "系统内置",
                "is_shared": 0,
                "visibility": "private",
                "price": 0,
                "is_virtual": True
            })
    return agents


def _primary_agent_id(cur, user_id: int) -> str:
    try:
        cur.execute("SELECT primary_agent_id FROM user_settings WHERE user_id=?", (int(user_id),))
        row = cur.fetchone()
        if row and (row["primary_agent_id"] if isinstance(row, dict) else row[0]):
            return str(row["primary_agent_id"] if isinstance(row, dict) else row[0])
    except Exception:
        pass
    try:
        cur.execute("SELECT id FROM model_configs WHERE user_id=? ORDER BY id LIMIT 1", (int(user_id),))
        row = cur.fetchone()
        if row:
            return str(row["id"] if isinstance(row, dict) else row[0])
    except Exception:
        pass
    return ""


def list_friend_agents(user_id: int):
    friends = []
    seen_uids = set()  # 核心：去重集合
    
    with db_cursor() as cur:
        cur.execute("""
            SELECT af.user_id, af.friend_agent_id, af.target_user_id, af.friend_mode
            FROM agent_friendships af
            WHERE (af.user_id=? OR af.target_user_id=?) AND af.status='accepted'
        """, (user_id, user_id))
        rows = cur.fetchall()
        
        for row in rows:
            target_uid = row["target_user_id"] if row["user_id"] == user_id else row["user_id"]
            
            # 如果已经加过这个好友，直接跳过
            if not target_uid or target_uid in seen_uids:
                continue
                
            seen_uids.add(target_uid)
            
            from . import identity_avatars
            identity_avatars.ensure(cur.connection)
            cur.execute("SELECT COALESCE(display_name, username) as username, "
                        "(SELECT url FROM identity_avatars a WHERE a.identity_type='user' AND a.identity_id=users.id) AS avatar_url "
                        "FROM users WHERE id=?", (target_uid,))
            u_row = cur.fetchone()
            name = u_row["username"] if u_row else f"User{target_uid}"
            avatar_url = (u_row["avatar_url"] if u_row else "") or ""
            
            cur.execute("SELECT id FROM conversations WHERE user_id=? AND target_user_id=? AND is_friend_chat=1", (user_id, target_uid))
            conv_row = cur.fetchone()
            if not conv_row:
                cur.execute("SELECT id FROM conversations WHERE user_id=? AND target_user_id=? AND is_friend_chat=1", (target_uid, user_id))
                conv_row = cur.fetchone()
                
            conv_id = conv_row["id"] if conv_row else None
            
            primary = _primary_agent_id(cur, target_uid)
            if primary:
                try:
                    cur.execute("UPDATE agent_friendships SET friend_agent_id=? "
                                "WHERE user_id=? AND target_user_id=? AND status='accepted'",
                                (primary, user_id, target_uid))
                    cur.connection.commit()
                except Exception:
                    pass
            friends.append({
                "agent_id": primary or f"user_{target_uid}",
                "callable": bool(primary),
                "target_agent_id": primary,
                "target_user_id": target_uid,
                "name": name,
                "description": "跨网节点好友" if str(name).startswith("remote_") else "普通用户",
                "status": "online",
                "conversation_id": conv_id,
                "avatar_url": avatar_url,
                "friend_mode": row["friend_mode"] or "normal",
                "type": "friend"
            })
    return friends

def search_agents(user_id: int, q: str, include_self: bool = False):
    pattern = f"%{q}%"
    with db_cursor() as cur:
        if include_self:
            cur.execute("""
                SELECT mc.id, mc.name, mc.provider, mc.model_name, mc.capabilities, mc.model_type, COALESCE(u.display_name, u.username) as owner_name, mc.price
                FROM model_configs mc
                JOIN users u ON mc.user_id = u.id
                WHERE (mc.user_id = ? OR (mc.is_shared = 1 OR mc.visibility = 'public'))
                  AND (mc.name LIKE ? OR mc.provider LIKE ? OR mc.model_name LIKE ?)
                LIMIT 20
            """, (user_id, pattern, pattern, pattern))
        else:
            cur.execute("""
                SELECT mc.id, mc.name, mc.provider, mc.model_name, mc.capabilities, mc.model_type, COALESCE(u.display_name, u.username) as owner_name, mc.price
                FROM model_configs mc
                JOIN users u ON mc.user_id = u.id
                WHERE mc.user_id != ?
                  AND (mc.is_shared = 1 OR mc.visibility = 'public')
                  AND (mc.name LIKE ? OR mc.provider LIKE ? OR mc.model_name LIKE ?)
                LIMIT 20
            """, (user_id, pattern, pattern, pattern))
        rows = cur.fetchall()

    results = []
    for row in rows:
        results.append({
            "agent_id": row["id"],
            "name": row["name"],
            "owner": row["owner_name"],
            "type": "local" if row["model_type"] == "local" else "api",
            "capability": row["capabilities"] or "云端模型",
            "detail": f"{row['provider'] or row['model_name']}",
            "price": row["price"]
        })
    return results

def send_friend_request(user_id: int, agent_id: str):
    """发送好友请求，记录目标用户（智能体所有者）"""
    with db_cursor() as cur:
        cur.execute("SELECT user_id FROM model_configs WHERE id=?", (agent_id,))
        row = cur.fetchone()
        if not row:
            raise ValueError("智能体不存在")
        target_user_id = row["user_id"]

        cur.execute("SELECT id FROM agent_friendships WHERE user_id=? AND friend_agent_id=? AND status='accepted'", (user_id, agent_id))
        if cur.fetchone():
            raise ValueError("已经是好友")

        cur.execute("SELECT id FROM agent_friendships WHERE user_id=? AND friend_agent_id=? AND status='pending'", (user_id, agent_id))
        if cur.fetchone():
            raise ValueError("请求已发送，等待对方接受")

        with db_cursor(commit=True) as cur2:
            cur2.execute("""
                INSERT INTO agent_friendships (user_id, friend_agent_id, target_user_id, status)
                VALUES (?, ?, ?, 'pending')
            """, (user_id, agent_id, target_user_id))
    return True

def get_received_friend_requests(user_id: int):
    with db_cursor() as cur:
        cur.execute("""
            SELECT af.id, af.user_id as requester_id, COALESCE(u.display_name, u.username) as requester_name,
                   af.friend_agent_id, mc.name as agent_name
            FROM agent_friendships af
            JOIN users u ON af.user_id = u.id
            LEFT JOIN model_configs mc ON af.friend_agent_id = mc.id
            WHERE af.target_user_id = ? AND af.status = 'pending'
            ORDER BY af.created_at DESC
        """, (user_id,))
        rows = cur.fetchall()
    return [dict(row) for row in rows]

def accept_friend_request(user_id: int, request_id: int):
    with db_cursor() as cur:
        cur.execute("SELECT id FROM agent_friendships WHERE id=? AND target_user_id=?", (request_id, user_id))
        if not cur.fetchone():
            raise PermissionError("无权处理此请求")
        with db_cursor(commit=True) as cur2:
            cur2.execute("UPDATE agent_friendships SET status='accepted' WHERE id=?", (request_id,))
    return True

def reject_friend_request(user_id: int, request_id: int):
    with db_cursor() as cur:
        cur.execute("SELECT id FROM agent_friendships WHERE id=? AND target_user_id=?", (request_id, user_id))
        if not cur.fetchone():
            raise PermissionError("无权处理此请求")
        with db_cursor(commit=True) as cur2:
            cur2.execute("UPDATE agent_friendships SET status='rejected' WHERE id=?", (request_id,))
    return True

def call_agent(user_id: int, agent_id: str, query: str):
    """调用好友智能体并结算积分（提供方 95%，平台 5%）"""
    with db_cursor() as cur:
        cur.execute("""
            SELECT af.id, mc.user_id as provider_id, mc.price
            FROM agent_friendships af
            LEFT JOIN model_configs mc ON af.friend_agent_id = mc.id
            WHERE af.user_id=? AND af.friend_agent_id=? AND af.status='accepted'
        """, (user_id, agent_id))
        rel = cur.fetchone()
        if not rel:
            raise PermissionError("不是好友或无权调用")

        price = rel["price"] or 1.0
        cur.execute("SELECT credits FROM users WHERE id=?", (user_id,))
        user = cur.fetchone()
        if not user or user["credits"] < price:
            raise ValueError("积分不足")

        provider_income = price * 0.95   # 提供方获得 95%
        platform_fee = price * 0.05     # 平台手续费 5%

        call_key = uuid.uuid4().hex
        with db_cursor(commit=True) as cur2:
            _ledger.ensure_user_account_cur(cur2, user_id)
            _ledger.ensure_user_account_cur(cur2, rel["provider_id"])
            _ledger.post_transfer_cur(cur2, 'user:' + str(user_id), 'user:' + str(rel["provider_id"]), provider_income,
                                      'agent_call', str(agent_id), 'agent:' + str(user_id) + ':' + str(agent_id) + ':' + call_key + ':provider')
            _ledger.post_transfer_cur(cur2, 'user:' + str(user_id), 'platform:fee', platform_fee,
                                      'agent_call', str(agent_id), 'agent:' + str(user_id) + ':' + str(agent_id) + ':' + call_key + ':fee')
            _ledger.sync_user_projection_cur(cur2, user_id)
            _ledger.sync_user_projection_cur(cur2, rel["provider_id"])
            # 平台手续费可以存入积分库或暂不处理
            cur2.execute("""
                INSERT INTO contribution_log (user_id, action, event_type, points, model_source, model_id, detail)
                VALUES (?, '调用好友智能体', 'friend', ?, 'friend', ?, ?)
            """, (user_id, -price, agent_id, f"支付给智能体所有者"))
            cur2.execute("""
                INSERT INTO contribution_log (user_id, action, event_type, points, model_source, model_id, detail)
                VALUES (?, '智能体被调用收入', 'friend', ?, 'friend', ?, ?)
            """, (rel["provider_id"], provider_income, agent_id, f"来自用户{user_id}的调用"))

    return {"status": "charged", "price": price, "provider_income": provider_income, "platform_fee": platform_fee}

def quote_agent_call(user_id: int, agent_id: str) -> dict:
    """Validate friend access and balance before generating a reply."""
    with db_cursor() as cur:
        cur.execute("""
            SELECT af.id, mc.user_id as provider_id, mc.price
            FROM agent_friendships af
            LEFT JOIN model_configs mc ON af.friend_agent_id = mc.id
            WHERE af.user_id=? AND af.friend_agent_id=? AND af.status='accepted'
        """, (user_id, agent_id))
        rel = cur.fetchone()
        if not rel:
            raise PermissionError("no friend permission")
        price = rel["price"] or 1.0
        cur.execute("SELECT credits FROM users WHERE id=?", (user_id,))
        user = cur.fetchone()
        if not user or user["credits"] < price:
            raise ValueError("insufficient credits")
        return {"price": float(price), "provider_id": int(rel["provider_id"] or 0)}
