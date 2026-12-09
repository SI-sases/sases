"""core/hive/ledger.py —— 账本快照计算。

只扫"官方账本"表，不扫用户私有数据。
所有官方节点对这些表应有一致视图。
"""
import hashlib
import json

# 锚定用：只扫跨节点应一致的数据（不含 transactions / contribution_log）
ANCHOR_TABLES = [
    ("groups",         ["id", "name", "owner_id"]),
    ("group_messages", ["id", "group_id", "sender_id", "content"]),
]

# 同步用：从节点镜像全量官方账本
SYNC_TABLES = [
    ("credit_accounts", ["account", "asset_type", "balance", "updated_at"]),
    ("credit_ledger",    ["id", "transaction_id", "idempotency_key", "business_type", "business_id",
                          "from_account", "to_account", "amount", "asset_type", "detail", "created_at",
                          "seq", "prev_hash", "hash"]),
    ("transactions",     ["id", "sender_id", "receiver_id", "amount", "tx_type", "status"]),
    ("contribution_log", ["id", "user_id", "event_type", "points"]),
    ("groups",           ["id", "name", "owner_id"]),
    ("group_messages",   ["id", "group_id", "sender_id", "content"]),
]

# 兼容旧引用
LEDGER_TABLES = SYNC_TABLES


def compute_ledger_hash():
    """返回 (hash, total_count, snapshot)。"""
    from core.db import get_connection
    conn = get_connection()
    try:
        cur = conn.cursor()
        snapshot = {}
        total = 0
        # Hive anchors must cover only groups replicated across nodes. Local-only
        # groups (for example test groups) must never make two nodes disagree.
        shared = None
        try:
            import os, json
            fp = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "federated_groups.json")
            raw = json.loads(open(fp, encoding="utf-8-sig").read())
            if isinstance(raw, list) and raw:
                shared = [str(x) for x in raw]
        except Exception:
            shared = None
        if shared:
            marks = ",".join("?" for _ in shared)
            if any("|" in str(x) for x in shared):
                # Nodes without global_group_id use the stable (name, owner)
                # identity of replicated groups. Only explicitly listed groups
                # are compared, so local test groups cannot poison the anchor.
                cur.execute("SELECT DISTINCT name,owner_id FROM groups WHERE (name||'|'||owner_id) IN (%s) ORDER BY name,owner_id" % marks, shared)
                snapshot["groups"] = [tuple(r) for r in cur.fetchall()]
                cur.execute("SELECT g.name,g.owner_id,m.sender_id,m.content "
                            "FROM group_messages m JOIN groups g ON g.id=m.group_id "
                            "WHERE (g.name||'|'||g.owner_id) IN (%s) ORDER BY g.name,g.owner_id,m.sender_id,m.content" % marks, shared)
                snapshot["group_messages"] = [tuple(r) for r in cur.fetchall()]
            else:
                cur.execute("SELECT global_group_id,name,owner_id FROM groups WHERE global_group_id IN (%s) ORDER BY 1" % marks, shared)
                snapshot["groups"] = [tuple(r) for r in cur.fetchall()]
                cur.execute("SELECT COALESCE(m.global_msg_id,'local:'||m.id),g.global_group_id,m.sender_id,m.content "
                            "FROM group_messages m JOIN groups g ON g.id=m.group_id "
                            "WHERE g.global_group_id IN (%s) ORDER BY 1" % marks, shared)
                snapshot["group_messages"] = [tuple(r) for r in cur.fetchall()]
            total = len(snapshot["groups"]) + len(snapshot["group_messages"])
        else:
            for table, cols in ANCHOR_TABLES:
                try:
                    cur.execute(f"SELECT {','.join(cols)} FROM {table} ORDER BY rowid")
                    rows = [tuple(r) for r in cur.fetchall()]
                except Exception:
                    rows = []
                snapshot[table] = rows
                total += len(rows)
        payload = json.dumps(snapshot, sort_keys=True, ensure_ascii=False, default=str)
        h = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return h, total, snapshot
    finally:
        conn.close()


def get_full_ledger():
    """返回完整账本数据（供 slave 同步用）——用 SYNC_TABLES。"""
    from core.db import get_connection
    conn = get_connection()
    try:
        cur = conn.cursor()
        snapshot = {}
        for table, cols in SYNC_TABLES:
            try:
                cur.execute(f"SELECT {','.join(cols)} FROM {table} ORDER BY rowid")
                rows = [tuple(r) for r in cur.fetchall()]
            except Exception:
                rows = []
            snapshot[table] = rows
        return snapshot
    finally:
        conn.close()