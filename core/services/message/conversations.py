import json
from datetime import datetime
from typing import Optional
from ...db import db_cursor

def list_conversations(user_id: int):
    with db_cursor() as cur:
        cur.execute("""
            SELECT c.id, c.title, c.agent_id, c.updated_at, c.unread_count, c.is_pinned,
                   c.target_user_id, c.is_friend_chat, c.friend_mode, c.skill_ids,
                   mc.name AS agent_name, mc.provider, mc.model_name AS model_name,
                   (SELECT content FROM messages WHERE conversation_id=c.id ORDER BY id DESC LIMIT 1) as last_message,
                   (SELECT sender FROM messages WHERE conversation_id=c.id ORDER BY id DESC LIMIT 1) as last_sender,
                   (SELECT sender_agent_id FROM messages WHERE conversation_id=c.id ORDER BY id DESC LIMIT 1) as last_sender_agent_id
            FROM conversations c
            LEFT JOIN model_configs mc ON c.agent_id = mc.id
            WHERE c.user_id=? AND (c.hidden IS NULL OR c.hidden=0)
            ORDER BY c.is_pinned DESC, c.updated_at DESC
        """, (user_id,))
        rows = cur.fetchall()

    conversations = []
    for row in rows:
        row = dict(row)
        if row.get("last_sender_agent_id"):
            with db_cursor() as cur2:
                cur2.execute("SELECT name FROM model_configs WHERE id=?", (row["last_sender_agent_id"],))
                agent = cur2.fetchone()
                row["last_sender_name"] = agent["name"] if agent else "智能体"
        else:
            row["last_sender_name"] = "我" if row.get("last_sender") == "user" else "AI"
        conversations.append(row)

    return conversations

def create_conversation(user_id: int, agent_id: str = None, title: str = "新会话"):
    if not agent_id:
        try:
            with db_cursor() as _cur:
                _row = _cur.execute("SELECT primary_agent_id FROM user_settings WHERE user_id=?", (user_id,)).fetchone()
            if _row:
                agent_id = (_row["primary_agent_id"] if isinstance(_row, dict) else _row[0]) or None
        except Exception:
            agent_id = None
    if agent_id and title == "新会话":
        if agent_id.startswith('sases_assistant'):
            title = 'SASES 助手'
        else:
            with db_cursor() as cur:
                cur.execute("SELECT name FROM model_configs WHERE id=?", (agent_id,))
                row = cur.fetchone()
                if row and row['name']:
                    title = row['name']
                cur.execute("SELECT COUNT(*) FROM conversations WHERE user_id=? AND agent_id=?", (user_id, agent_id))
                if (cur.fetchone() or [0])[0] > 0:
                    title = title + " · " + datetime.now().strftime("%m-%d %H:%M")
                
    with db_cursor(commit=True) as cur:
        cur.execute("""
            INSERT INTO conversations (user_id, agent_id, title)
            VALUES (?, ?, ?)
        """, (user_id, agent_id, title))
        return cur.lastrowid

def get_messages(user_id: int, conversation_id: int, limit: int = 50, offset: int = 0, after_id: Optional[int] = None):
    with db_cursor() as cur:
        cur.execute("SELECT id,target_user_id FROM conversations WHERE id=? AND user_id=?", (conversation_id, user_id))
        conv = cur.fetchone()
        if not conv:
            return None
        friend_avatar = ""
        if conv["target_user_id"]:
            from .. import identity_avatars
            identity_avatars.ensure(cur.connection)
            cur.execute("SELECT url FROM identity_avatars WHERE identity_type='user' AND identity_id=?",
                        (conv["target_user_id"],))
            av = cur.fetchone()
            friend_avatar = av["url"] if av else ""

        query = """
            SELECT m.id, m.sender, m.content, m.sender_agent_id, m.created_at, m.attachments,
                   m.hlc_ts, m.origin_node, m.references_json,
                   CASE WHEN m.sender_agent_id IS NOT NULL THEN mc.name
                        WHEN m.sender = 'user' THEN '我'
                        ELSE 'AI' END as sender_name
            FROM messages m
            LEFT JOIN model_configs mc ON m.sender_agent_id = mc.id
            WHERE m.conversation_id=?
        """
        params = [conversation_id]

        if after_id is not None:
            query += " AND m.id > ?"
            params.append(after_id)

        query += " ORDER BY m.id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        cur.execute(query, params)
        rows = cur.fetchall()

    messages = [dict(row) for row in rows]
    import json as _json
    for m in messages:
        try:
            m["references"] = _json.loads(m.pop("references_json", "") or "[]")
        except Exception:
            m["references"] = []
        if m.get("sender") == "friend":
            m["sender_avatar_url"] = friend_avatar
    messages.reverse()
    return messages

def mark_conversation_read(user_id: int, conversation_id: int):
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE conversations SET unread_count=0 WHERE id=? AND user_id=?", (conversation_id, user_id))
    return True

def toggle_pin_conversation(user_id: int, conversation_id: int, pinned: bool):
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE conversations SET is_pinned=? WHERE id=? AND user_id=?", (1 if pinned else 0, conversation_id, user_id))
    return True

def delete_conversation(user_id: int, conversation_id: int):
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM swarm_pending_tasks WHERE conversation_id=?", (conversation_id,))
        cur.execute("DELETE FROM swarm_reviews WHERE conversation_id=?", (conversation_id,))
        cur.execute("DELETE FROM messages WHERE conversation_id=?", (conversation_id,))
        cur.execute("DELETE FROM conversations WHERE id=? AND user_id=?", (conversation_id, user_id))
    return True

