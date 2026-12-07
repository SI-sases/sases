#!/usr/bin/env python3
"""Read-only conversation integrity audit; optional safe repair."""
from __future__ import annotations

import argparse
import json

from core.db import db_cursor


def scan() -> dict:
    with db_cursor() as cur:
        cur.execute(
            "SELECT m.conversation_id,COUNT(*) n FROM messages m "
            "LEFT JOIN conversations c ON c.id=m.conversation_id "
            "WHERE c.id IS NULL GROUP BY m.conversation_id ORDER BY m.conversation_id")
        orphan_messages = [dict(r) for r in cur.fetchall()]
        cur.execute(
            "SELECT a.conversation_id,COUNT(*) n FROM agent_messages a "
            "LEFT JOIN conversations c ON c.id=a.conversation_id "
            "WHERE c.id IS NULL GROUP BY a.conversation_id ORDER BY a.conversation_id")
        orphan_agents = [dict(r) for r in cur.fetchall()]
        cur.execute(
            "SELECT c.id,COUNT(m.id) n FROM conversations c "
            "LEFT JOIN messages m ON m.conversation_id=c.id "
            "GROUP BY c.id HAVING COUNT(m.id)=0 ORDER BY c.id")
        empty_conversations = [dict(r) for r in cur.fetchall()]
    return {
        "orphan_messages": orphan_messages,
        "orphan_agent_messages": orphan_agents,
        "empty_conversations": empty_conversations,
    }


def repair_safe() -> dict:
    """Only repair orphans whose user can be proven from chat_turns."""
    repaired = []
    with db_cursor(commit=True) as cur:
        cur.execute(
            "SELECT a.conversation_id,COUNT(*) n,"
            "(SELECT user_id FROM chat_turns t WHERE t.conversation_id=a.conversation_id LIMIT 1) uid "
            "FROM agent_messages a LEFT JOIN conversations c ON c.id=a.conversation_id "
            "WHERE c.id IS NULL GROUP BY a.conversation_id")
        rows = [dict(r) for r in cur.fetchall()]
        for row in rows:
            cid, uid = row.get("conversation_id"), row.get("uid")
            if not uid:
                continue
            cur.execute("SELECT 1 FROM conversations WHERE id=?", (cid,))
            if cur.fetchone():
                continue
            cur.execute(
                "INSERT INTO conversations(id,user_id,agent_id,title,mode,unread_count,is_pinned,created_at,updated_at) "
                "VALUES(?,?,?,?, 'normal',0,0,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
                (cid, uid, "sases_api_o26nglic", "恢复会话 " + str(cid)))
            cur.execute(
                "INSERT INTO messages(conversation_id,sender,content,sender_agent_id,created_at,msg_type) "
                "SELECT ?,role,content,CASE WHEN role='assistant' THEN 'sases_api_o26nglic' END,"
                "COALESCE(created_at,CURRENT_TIMESTAMP),'standard' FROM agent_messages "
                "WHERE conversation_id=? AND role IN ('user','assistant') AND COALESCE(content,'')<>'' "
                "AND content NOT LIKE '[SUMMARY]:%' ORDER BY seq",
                (cid, cid))
            repaired.append({"conversation_id": cid, "user_id": uid})
    return {"repaired": repaired}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repair", action="store_true")
    args = parser.parse_args()
    if args.repair:
        print(json.dumps(repair_safe(), ensure_ascii=False))
    print(json.dumps(scan(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
