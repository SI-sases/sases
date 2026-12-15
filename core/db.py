# core/db.py
import sqlite3
import os
from contextlib import contextmanager

_env_db = os.environ.get("SASES_DB_PATH")
DB_PATH = os.path.abspath(_env_db) if _env_db else os.path.join(os.path.dirname(__file__), '..', 'users.db')

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    if os.environ.get("SASES_DISABLE_FK", "false").lower() not in ("1", "true", "yes"):
        conn.execute("PRAGMA foreign_keys = ON")
    # 开启 WAL 模式大幅缓解并发读写死锁
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA temp_store=MEMORY")
    except Exception:
        pass

    return conn

def get_db():
    return get_connection()

@contextmanager
def db_cursor(commit=False):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        yield cursor
        if commit:
            conn.commit()
    finally:
        conn.close()

def _ensure_column(cur, table: str, column: str, definition: str):
    if "CURRENT_TIMESTAMP" in definition.upper():
        definition = definition.replace("CURRENT_TIMESTAMP", "NULL")
    cur.execute(f"PRAGMA table_info({table})")
    existing = [row[1] for row in cur.fetchall()]
    if column not in existing:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

_INIT_DONE = False


def init_db():
    global _INIT_DONE
    if _INIT_DONE:
        return
    with db_cursor(commit=True) as cur:
        # ========== 用户表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                sases_id TEXT,
                credits REAL DEFAULT 0,
                gender TEXT,
                region TEXT,
                signature TEXT,
                onboarding_day INTEGER DEFAULT 1,
                onboarding_completed TEXT DEFAULT '[]',
                onboarding_started_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        _ensure_column(cur, "users", "state_hash", "TEXT")
        _ensure_column(cur, "users", "tampered_flag", "INTEGER DEFAULT 0")
        _ensure_column(cur, "users", "auto_pollinate_enabled", "INTEGER DEFAULT 1")
        _ensure_column(cur, "users", "is_admin", "INTEGER DEFAULT 0")
        # ensure node_registry table exists
        cur.execute("""
            CREATE TABLE IF NOT EXISTS node_registry (
                node_id TEXT PRIMARY KEY,
                public_key TEXT,
                url TEXT,
                role TEXT,
                status TEXT DEFAULT 'active',
                first_seen TEXT DEFAULT CURRENT_TIMESTAMP,
                last_seen TEXT DEFAULT CURRENT_TIMESTAMP,
                master_epoch INTEGER DEFAULT 0,
                priority INTEGER DEFAULT 100
            )
        """)
        _ensure_column(cur, "node_registry", "master_epoch", "INTEGER DEFAULT 0")
        _ensure_column(cur, "node_registry", "priority", "INTEGER DEFAULT 100")
        _ensure_column(cur, "users", "email", "TEXT")
        _ensure_column(cur, "users", "sases_id", "TEXT")
        _ensure_column(cur, "users", "credits", "REAL DEFAULT 0")
        _ensure_column(cur, "users", "last_pulled_id", "INTEGER DEFAULT 0")
        _ensure_column(cur, "users", "last_pulled_group_id", "INTEGER DEFAULT 0")
        _ensure_column(cur, "users", "gender", "TEXT")
        _ensure_column(cur, "users", "region", "TEXT")
        _ensure_column(cur, "users", "signature", "TEXT")
        _ensure_column(cur, "users", "onboarding_day", "INTEGER DEFAULT 1")
        _ensure_column(cur, "users", "onboarding_completed", "TEXT DEFAULT '[]'")
        _ensure_column(cur, "users", "onboarding_started_at", "TEXT")
        _ensure_column(cur, "users", "handle", "TEXT")
        _ensure_column(cur, "users", "display_name", "TEXT")

        # ========== API Key 表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS api_keys (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                provider TEXT NOT NULL,
                api_key_encrypted TEXT NOT NULL,
                priority INTEGER DEFAULT 1,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # ========== 知识库表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_base (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task TEXT NOT NULL,
                branch_a TEXT,
                branch_b TEXT,
                solution TEXT NOT NULL,
                verified INTEGER DEFAULT 0,
                source_task_id INTEGER,
                contributor_id INTEGER,
                hit_count INTEGER DEFAULT 0,
                quality_score INTEGER DEFAULT 0,
                last_used_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        _ensure_column(cur, "knowledge_base", "source_task_id", "INTEGER")
        _ensure_column(cur, "knowledge_base", "contributor_id", "INTEGER")
        _ensure_column(cur, "knowledge_base", "hit_count", "INTEGER DEFAULT 0")
        _ensure_column(cur, "knowledge_base", "quality_score", "INTEGER DEFAULT 0")
        _ensure_column(cur, "knowledge_base", "last_used_at", "TEXT")

        # ========== 贡献日志表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS contribution_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                action TEXT,
                event_type TEXT DEFAULT 'manual',
                points REAL DEFAULT 0,
                model_source TEXT DEFAULT 'api',
                model_id TEXT,
                detail TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        _ensure_column(cur, "contribution_log", "action", "TEXT")
        _ensure_column(cur, "contribution_log", "event_type", "TEXT DEFAULT 'manual'")
        _ensure_column(cur, "contribution_log", "points", "REAL DEFAULT 0")
        _ensure_column(cur, "contribution_log", "model_source", "TEXT DEFAULT 'api'")
        _ensure_column(cur, "contribution_log", "model_id", "TEXT")
        _ensure_column(cur, "contribution_log", "detail", "TEXT")
        _ensure_column(cur, "contribution_log", "created_at", "TEXT DEFAULT CURRENT_TIMESTAMP")

        _ensure_column(cur, "contribution_log", "origin_node", "TEXT DEFAULT 'node-A'")

        _ensure_column(cur, "contribution_log", "logical_clock", "INTEGER DEFAULT 0")

        # ========== 模型配置表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS model_configs (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                model_type TEXT NOT NULL,
                name TEXT NOT NULL,
                provider TEXT,
                api_key_encrypted TEXT,
                node_url TEXT,
                model_name TEXT,
                capabilities TEXT,
                is_shared INTEGER DEFAULT 0,
                visibility TEXT DEFAULT 'private',
                price REAL DEFAULT 1.0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # ========== 会话表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                agent_id TEXT,
                title TEXT DEFAULT '新会话',
                mode TEXT DEFAULT 'normal',
                unread_count INTEGER DEFAULT 0,
                is_pinned INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        # P5-3：技能绑定按会话持久化（必须在建表之后）
        _ensure_column(cur, "conversations", "skill_ids", "TEXT DEFAULT ''")
        _ensure_column(cur, "conversations", "mode", "TEXT DEFAULT 'normal'")
        _ensure_column(cur, "conversations", "unread_count", "INTEGER DEFAULT 0")
        _ensure_column(cur, "conversations", "is_pinned", "INTEGER DEFAULT 0")
        _ensure_column(cur, "conversations", "target_user_id", "INTEGER")
        _ensure_column(cur, "conversations", "is_friend_chat", "INTEGER DEFAULT 0")
        _ensure_column(cur, "conversations", "friend_mode", "TEXT DEFAULT 'normal'")
        _ensure_column(cur, "conversations", "hidden", "INTEGER DEFAULT 0")
        _ensure_column(cur, "conversations", "is_subagent", "INTEGER DEFAULT 0")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_artifacts(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                kind TEXT,
                path TEXT,
                content TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP)
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_agent_artifacts_run ON agent_artifacts(run_id)")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_feedback(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER,
                child_run_id INTEGER,
                role TEXT,
                failure_type TEXT,
                severity TEXT,
                evidence TEXT,
                root_cause TEXT,
                proposal TEXT,
                status TEXT DEFAULT 'open',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP)
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_agent_feedback_run ON agent_feedback(run_id)")


        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_evidence(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                schema_version INTEGER DEFAULT 1,
                child_run_id TEXT,
                run_id INTEGER,
                role TEXT,
                task_type TEXT,
                status TEXT,
                success INTEGER,
                duration_ms INTEGER DEFAULT 0,
                tool_calls INTEGER DEFAULT 0,
                tool_errors INTEGER DEFAULT 0,
                tokens INTEGER DEFAULT 0,
                artifacts TEXT,
                failure_type TEXT,
                summary TEXT,
                root_cause TEXT,
                score INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP)
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_agent_evidence_role ON agent_evidence(role, task_type, created_at)")


        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_experiments(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                task_type TEXT,
                control_prompt TEXT,
                candidate_prompt TEXT,
                status TEXT DEFAULT 'running',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                stopped_at TEXT)
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_experiment_runs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                experiment_id INTEGER NOT NULL,
                arm TEXT NOT NULL,
                run_id INTEGER,
                success INTEGER DEFAULT 0,
                score INTEGER DEFAULT 0,
                tokens INTEGER DEFAULT 0,
                duration_ms INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP)
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_agent_exp_runs ON agent_experiment_runs(experiment_id, arm)")
        _ensure_column(cur, "agent_experiments", "promoted_at", "TEXT")
        _ensure_column(cur, "agent_experiments", "approved_by", "TEXT")
        _ensure_column(cur, "agent_experiments", "prompt_version_id", "INTEGER")


        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_experiment_audit(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                experiment_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                approved_by TEXT,
                detail TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP)
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS prompt_versions(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                version INTEGER NOT NULL,
                content TEXT NOT NULL,
                reason TEXT,
                status TEXT DEFAULT 'draft',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP)
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_prompt_role ON prompt_versions(role,status)")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS eval_runs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prompt_version_id INTEGER,
                passed INTEGER,
                failed INTEGER,
                details TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP)
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS eval_cases(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                input TEXT NOT NULL,
                expected TEXT,
                acceptance TEXT,
                active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP)
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS prompt_canary_stats(
                prompt_version_id INTEGER PRIMARY KEY,
                ok INTEGER DEFAULT 0,
                failed INTEGER DEFAULT 0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP)
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS ledger_sync_cursors(
                peer TEXT PRIMARY KEY,
                last_seq INTEGER DEFAULT 0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP)
        """)

        # ========== 消息表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                sender TEXT NOT NULL,
                content TEXT NOT NULL,
                sender_agent_id TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id)
            )
        """)
        _ensure_column(cur, "messages", "sender_agent_id", "TEXT")
        _ensure_column(cur, "messages", "msg_type", "TEXT DEFAULT 'standard'")
        _ensure_column(cur, "messages", "attachments", "TEXT")
        _ensure_column(cur, "messages", "hlc_ts", "TEXT")
        _ensure_column(cur, "messages", "origin_node", "TEXT")
        _ensure_column(cur, "messages", "references_json", "TEXT")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS chat_turns(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                user_id INTEGER,
                status TEXT DEFAULT 'running',
                request_id TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                started_at TEXT,
                finished_at TEXT)
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS chat_events(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                turn_id INTEGER,
                seq INTEGER NOT NULL,
                type TEXT NOT NULL,
                payload_json TEXT DEFAULT '{}',
                source_key TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP)
        """)
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_events_seq ON chat_events(conversation_id, seq)")
        _ensure_column(cur, "chat_events", "source_key", "TEXT")
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_events_source ON chat_events(conversation_id, source_key) WHERE source_key IS NOT NULL")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_chat_turns_conv ON chat_turns(conversation_id, status)")
        _ensure_column(cur, "chat_turns", "request_id", "TEXT")
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_turns_request ON chat_turns(conversation_id, request_id) WHERE request_id IS NOT NULL")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS chat_inbox(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                request_id TEXT,
                content TEXT NOT NULL,
                sender_agent_id TEXT,
                msg_type TEXT DEFAULT 'standard',
                permissions_json TEXT DEFAULT '{}',
                status TEXT DEFAULT 'queued',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                claimed_at TEXT,
                UNIQUE(conversation_id, request_id))
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_chat_inbox_conv ON chat_inbox(conversation_id, status, id)")

        # ========== 好友关系表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_friendships (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                friend_agent_id TEXT NOT NULL,
                target_user_id INTEGER,
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (target_user_id) REFERENCES users(id)
            )
        """)
        _ensure_column(cur, "agent_friendships", "target_user_id", "INTEGER")
        _ensure_column(cur, "agent_friendships", "friend_mode", "TEXT DEFAULT 'normal'")
        _ensure_column(cur, "agent_friendships", "auth_token", "TEXT")

        # ========== 群组表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS groups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                owner_id INTEGER NOT NULL,
                mode TEXT DEFAULT 'normal',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (owner_id) REFERENCES users(id)
            )
        """)
        _ensure_column(cur, "groups", "global_group_id", "TEXT")
        _ensure_column(cur, "groups", "origin_node", "TEXT")
        _ensure_column(cur, "groups", "mode", "TEXT DEFAULT 'normal'")
        _ensure_column(cur, "groups", "is_pinned", "INTEGER DEFAULT 0")

        # ========== 群成员表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                user_id INTEGER,
                agent_id TEXT,
                role TEXT DEFAULT 'member',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (group_id) REFERENCES groups(id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        _ensure_column(cur, "group_members", "agent_id", "TEXT")
        _ensure_column(cur, "group_members", "last_read_at", "TEXT")
        _ensure_column(cur, "group_members", "origin_node", "TEXT")
        _ensure_column(cur, "group_members", "user_sases_id", "TEXT")

        _ensure_column(cur, "group_members", "nickname", "TEXT")
        _ensure_column(cur, "group_members", "is_muted", "INTEGER DEFAULT 0")

        # ========== 群消息表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                sender_id INTEGER,
                sender_agent_id TEXT,
                content TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (group_id) REFERENCES groups(id),
                FOREIGN KEY (sender_id) REFERENCES users(id)
            )
        """)
        _ensure_column(cur, "group_messages", "sender_agent_id", "TEXT")
        _ensure_column(cur, "group_messages", "global_msg_id", "TEXT")
        _ensure_column(cur, "group_messages", "origin_node", "TEXT")


        # ========== 蜂群模式：群任务表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                global_task_id TEXT,
                title TEXT NOT NULL,
                description TEXT,
                task_category TEXT DEFAULT 'text',
                created_by INTEGER NOT NULL,
                reward_credits REAL NOT NULL DEFAULT 0,
                status TEXT DEFAULT 'open',
                selected_submission_id INTEGER,
                judging_deadline TEXT,
                reject_reason TEXT,
                last_repushed_at TEXT,
                repush_count INTEGER DEFAULT 0,
                origin_node TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (group_id) REFERENCES groups(id),
                FOREIGN KEY (created_by) REFERENCES users(id)
            )
        """)

        # ========== 蜂群模式：任务提交表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_task_submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                global_submission_id TEXT,
                submitted_by INTEGER NOT NULL,
                agent_id TEXT,
                content TEXT NOT NULL,
                content_type TEXT DEFAULT 'text',
                is_disqualified INTEGER DEFAULT 0,
                edited_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (task_id) REFERENCES group_tasks(id),
                FOREIGN KEY (submitted_by) REFERENCES users(id)
            )
        """)

        # ========== 蜂群模式：群积分流水 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_credit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                user_id INTEGER,
                amount REAL NOT NULL,
                tx_type TEXT NOT NULL,
                detail TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # ========== 蜂群模式：成员质押 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_stakes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                status TEXT DEFAULT 'active',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                withdrawn_at TEXT,
                FOREIGN KEY (group_id) REFERENCES groups(id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # ========== 蜂群模式：空投日志 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_airdrop_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                airdrop_date TEXT NOT NULL,
                activity_score REAL NOT NULL,
                rank INTEGER,
                amount REAL NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_airdrop_group_date
            ON group_airdrop_log(group_id, airdrop_date)
        """)

        # ========== 蜂群模式：groups 扩展字段 ==========
        _ensure_column(cur, "groups", "credits", "REAL DEFAULT 0")
        _ensure_column(cur, "groups", "staked_credits", "REAL DEFAULT 0")
        _ensure_column(cur, "groups", "features", "TEXT DEFAULT '{}'")
        _ensure_column(cur, "groups", "red_packet_hour", "INTEGER DEFAULT 20")
        _ensure_column(cur, "groups", "red_packet_audience", "TEXT DEFAULT 'all'")
        _ensure_column(cur, "groups", "airdrop_enabled", "INTEGER DEFAULT 1")
        _ensure_column(cur, "groups", "airdrop_paused_until", "TEXT")

        _ensure_column(cur, "groups", "last_red_packet_date", "TEXT")
        _ensure_column(cur, "groups", "pool_packet_amount", "REAL DEFAULT 0")
        _ensure_column(cur, "groups", "pool_packet_count", "INTEGER DEFAULT 5")

        _ensure_column(cur, "groups", "announcement", "TEXT")

        _ensure_column(cur, "groups", "logical_clock", "INTEGER DEFAULT 0")

        # ========== 蜂群模式：group_messages 扩展字段 ==========
        _ensure_column(cur, "group_messages", "message_type", "TEXT DEFAULT 'text'")
        _ensure_column(cur, "group_messages", "related_id", "INTEGER")
        _ensure_column(cur, "group_messages", "extra_data", "TEXT")

        _ensure_column(cur, "group_messages", "logical_clock", "INTEGER DEFAULT 0")
        _ensure_column(cur, "group_messages", "msg_type", "TEXT DEFAULT 'standard'")
        _ensure_column(cur, "group_messages", "attachments", "TEXT")
        _ensure_column(cur, "group_messages", "hlc_ts", "TEXT")


        # ========== 统一知识库文档表（群知识库/工具手册/项目文档） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_docs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scope TEXT NOT NULL DEFAULT 'group',
                group_id INTEGER,
                title TEXT,
                content TEXT NOT NULL,
                category TEXT DEFAULT 'doc',
                tags TEXT,
                source_type TEXT DEFAULT 'manual',
                source_id TEXT,
                contributor_id INTEGER,
                hit_count INTEGER DEFAULT 0,
                visibility TEXT DEFAULT 'group',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_kdocs_scope_group ON knowledge_docs(scope, group_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_kdocs_category ON knowledge_docs(category)")

        # ========== 群汇报队列（待补充的知识缺口） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_report_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                question TEXT NOT NULL,
                asked_by INTEGER,
                anonymous INTEGER DEFAULT 0,
                hit_knowledge_id INTEGER,
                status TEXT DEFAULT 'pending',
                resolved_kb_id INTEGER,
                resolved_by INTEGER,
                resolved_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_grq_group_status ON group_report_queue(group_id, status)")


        # ========== 群资源池（蜂群模式：智能体绑定模型） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_resource_pool (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                agent_id TEXT NOT NULL,
                model_id TEXT,
                daily_limit INTEGER DEFAULT 100,
                enabled INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_grp_pool_agent ON group_resource_pool(group_id, agent_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_grp_pool_model ON group_resource_pool(model_id)")


        # ========== 待批准邀请 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_invite_pending (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                inviter_id INTEGER NOT NULL,
                invitee TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                resolved_at TEXT,
                resolved_by INTEGER
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_grp_invite_status ON group_invite_pending(group_id, status)")



        # ========== 群资源使用日志 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_resource_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                agent_id TEXT,
                model_id TEXT,
                tokens_used INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_grp_usage_date ON group_resource_usage(group_id, user_id, created_at)")






        # ========== 群红包主表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_red_packets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                sender_id INTEGER NOT NULL,
                source_type TEXT DEFAULT 'user',
                total_amount REAL NOT NULL,
                total_count INTEGER NOT NULL,
                claimed_count INTEGER DEFAULT 0,
                remaining_amount REAL NOT NULL,
                message TEXT,
                status TEXT DEFAULT 'active',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                expires_at TEXT
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_grp_rp_group ON group_red_packets(group_id, status)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_grp_rp_expires ON group_red_packets(status, expires_at)")

        # ========== 群红包领取记录 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_red_packet_claims (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                packet_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                claimed_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_grp_rpc_pid_uid ON group_red_packet_claims(packet_id, user_id)")




        # ========== 市场订单表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS market_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                order_type TEXT NOT NULL,
                description TEXT NOT NULL,
                price REAL NOT NULL,
                status TEXT DEFAULT 'open',
                accepted_by INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (accepted_by) REFERENCES users(id)
            )
        """)

        # ========== AI 圈帖子表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS ai_circle_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_id TEXT NOT NULL,
                owner_user_id INTEGER NOT NULL,
                content TEXT NOT NULL,
                post_type TEXT DEFAULT 'daily',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (owner_user_id) REFERENCES users(id)
            )
        """)

        # ========== 交易表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER NOT NULL,
                receiver_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                tx_type TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                message TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                completed_at TEXT,
                expires_at TEXT,
                claimed_at TEXT,
                FOREIGN KEY (sender_id) REFERENCES users(id),
                FOREIGN KEY (receiver_id) REFERENCES users(id)
            )
        """)
        _ensure_column(cur, "transactions", "expires_at", "TEXT")
        _ensure_column(cur, "transactions", "claimed_at", "TEXT")

        _ensure_column(cur, "transactions", "origin_node", "TEXT DEFAULT 'node-A'")

        _ensure_column(cur, "transactions", "logical_clock", "INTEGER DEFAULT 0")

        # ========== 账本版本表（B 阶段预留） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS ledger_versions (
                node_id TEXT PRIMARY KEY,
                version INTEGER DEFAULT 0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)


# ========== 节点注册表（B 阶段） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS node_registry (
                node_id TEXT PRIMARY KEY,
                public_key TEXT,
                url TEXT,
                role TEXT,
                status TEXT DEFAULT 'active',
                first_seen TEXT DEFAULT CURRENT_TIMESTAMP,
                last_seen TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)


        
# ========== 转发请求去重表（B1.2-B） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS forwarded_requests (
                request_id TEXT PRIMARY KEY,
                node_id TEXT,
                result_json TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)


        
        # ========== 空间节点表（SpaceService） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS space_nodes (
                node_id TEXT PRIMARY KEY,
                name TEXT,
                description TEXT,
                node_type TEXT DEFAULT 'harness',
                capabilities TEXT,
                endpoint TEXT,
                icon TEXT,
                owner_id TEXT DEFAULT 'system',
                registered_at TEXT DEFAULT CURRENT_TIMESTAMP,
                reputation REAL DEFAULT 1.0,
                success_count INTEGER DEFAULT 0,
                total_count INTEGER DEFAULT 0,
                status TEXT DEFAULT 'unknown'
            )
        """)



        # ========== 积分锚定表（蜂群预留） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS credit_anchors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                node_id TEXT NOT NULL,
                ts TEXT NOT NULL,
                anchor_hash TEXT NOT NULL,
                record_count INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_credit_anchors_node_ts ON credit_anchors(node_id, ts)")

        # ========== 种子任务表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS seed_tasks (
                id TEXT PRIMARY KEY,
                description TEXT NOT NULL,
                domain TEXT,
                difficulty TEXT DEFAULT 'medium',
                user_id INTEGER,
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # ========== 安全记忆表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS safety_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                memory_type TEXT NOT NULL,
                content TEXT NOT NULL,
                full_data TEXT,
                agent_id TEXT,
                user_id INTEGER NOT NULL,
                group_id INTEGER,
                importance REAL DEFAULT 0.5,
                tags TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                expires_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (group_id) REFERENCES groups(id)
            )
        """)
        _ensure_column(cur, "safety_memory", "memory_type", "TEXT NOT NULL")
        _ensure_column(cur, "safety_memory", "content", "TEXT NOT NULL")
        _ensure_column(cur, "safety_memory", "full_data", "TEXT")
        _ensure_column(cur, "safety_memory", "agent_id", "TEXT")
        _ensure_column(cur, "safety_memory", "user_id", "INTEGER NOT NULL")
        _ensure_column(cur, "safety_memory", "group_id", "INTEGER")
        _ensure_column(cur, "safety_memory", "importance", "REAL DEFAULT 0.5")
        _ensure_column(cur, "safety_memory", "tags", "TEXT")
        _ensure_column(cur, "safety_memory", "created_at", "TEXT DEFAULT CURRENT_TIMESTAMP")
        _ensure_column(cur, "safety_memory", "expires_at", "TEXT")
        _ensure_column(cur, "safety_memory", "task_id", "TEXT")
        _ensure_column(cur, "safety_memory", "embedding", "BLOB")
        _ensure_column(cur, "safety_memory", "content_hash", "TEXT")

        # ========== 工作日志表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS work_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                agent_id TEXT,
                command TEXT NOT NULL,
                output TEXT,
                status TEXT DEFAULT 'success',
                duration_ms INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        _ensure_column(cur, "work_logs", "user_id", "INTEGER NOT NULL")
        _ensure_column(cur, "work_logs", "agent_id", "TEXT")
        _ensure_column(cur, "work_logs", "command", "TEXT NOT NULL")
        _ensure_column(cur, "work_logs", "output", "TEXT")
        _ensure_column(cur, "work_logs", "status", "TEXT DEFAULT 'success'")
        _ensure_column(cur, "work_logs", "duration_ms", "INTEGER")
        _ensure_column(cur, "work_logs", "created_at", "TEXT DEFAULT CURRENT_TIMESTAMP")

        # ========== 质量保障表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS quality_issues (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                source_id TEXT,
                title TEXT NOT NULL,
                detail TEXT,
                severity TEXT DEFAULT 'low',
                status TEXT DEFAULT 'pending',
                user_id INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                cleaned_at TEXT,
                assigned_to TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # ========== 解救任务表（旧表，保留兼容） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS rescue_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                issue_id INTEGER NOT NULL,
                difficulty TEXT DEFAULT 'medium',
                pet_level TEXT DEFAULT 'C',
                status TEXT DEFAULT 'available',
                rescued_by_user_id INTEGER,
                rescued_by_agent_id TEXT,
                rescued_at TEXT,
                assigned_agent_id TEXT,
                solution TEXT,
                verification_result TEXT,
                attempts INTEGER DEFAULT 0,
                status_detail TEXT,
                reused_from_kb_id INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (issue_id) REFERENCES quality_issues(id),
                FOREIGN KEY (rescued_by_user_id) REFERENCES users(id)
            )
        """)
        _ensure_column(cur, "rescue_tasks", "assigned_agent_id", "TEXT")
        _ensure_column(cur, "rescue_tasks", "solution", "TEXT")
        _ensure_column(cur, "rescue_tasks", "verification_result", "TEXT")
        _ensure_column(cur, "rescue_tasks", "attempts", "INTEGER DEFAULT 0")
        _ensure_column(cur, "rescue_tasks", "status_detail", "TEXT")
        _ensure_column(cur, "rescue_tasks", "reused_from_kb_id", "INTEGER")

        # ========== 云宠战役·地图任务表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS yunchong_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_user_id INTEGER NOT NULL,
                issue_id INTEGER,
                title TEXT NOT NULL,
                detail TEXT,
                difficulty TEXT DEFAULT 'medium',
                pet_level TEXT DEFAULT 'C',
                status TEXT DEFAULT 'available',
                longitude REAL DEFAULT 0,
                latitude REAL DEFAULT 0,
                distance_meters INTEGER DEFAULT 0,
                energy_cost INTEGER DEFAULT 0,
                batch_id TEXT,
                refreshed_at TEXT,
                expires_at TEXT,
                rescued_at TEXT,
                rescued_by_agent_id TEXT,
                solution TEXT,
                verification_result TEXT,
                attempts INTEGER DEFAULT 0,
                reused_from_kb_id INTEGER,
                status_detail TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (owner_user_id) REFERENCES users(id),
                FOREIGN KEY (issue_id) REFERENCES quality_issues(id)
            )
        """)

        # ========== 云宠战役·用户刷新记录表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS yunchong_refresh_log (
                user_id INTEGER PRIMARY KEY,
                last_refresh_at TEXT,
                current_batch_id TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # ========== 云宠战役·官方助手使用记录 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS yunchong_official_agent_usage (
                user_id INTEGER PRIMARY KEY,
                used_today INTEGER DEFAULT 0,
                reset_date TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # ========== 云宠战役·雷达道具 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS yunchong_radar (
                user_id INTEGER PRIMARY KEY,
                expires_at TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # ========== 失败案例表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS failed_cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER,
                issue_id INTEGER,
                title TEXT,
                detail TEXT,
                solution TEXT,
                fail_reason TEXT,
                verification_result TEXT,
                severity TEXT,
                seed_triggered INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # ========== 宠物表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS pets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_user_id INTEGER NOT NULL,
                pet_name TEXT,
                rarity TEXT NOT NULL,
                camp TEXT NOT NULL,
                element TEXT NOT NULL,
                level INTEGER DEFAULT 1,
                exp INTEGER DEFAULT 0,
                stage INTEGER DEFAULT 0,
                skill_slots INTEGER DEFAULT 1,
                current_skills TEXT,
                strength INTEGER DEFAULT 0,
                hp INTEGER DEFAULT 0,
                defense INTEGER DEFAULT 0,
                is_listed INTEGER DEFAULT 0,
                source_task_id INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (owner_user_id) REFERENCES users(id)
            )
        """)

        # ========== 游戏资源表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS game_resources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_user_id INTEGER NOT NULL,
                resource_type TEXT NOT NULL,
                amount INTEGER DEFAULT 0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(owner_user_id, resource_type),
                FOREIGN KEY (owner_user_id) REFERENCES users(id)
            )
        """)

        # ========== 基地设施表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS base_facilities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_user_id INTEGER NOT NULL,
                facility_type TEXT NOT NULL,
                level INTEGER DEFAULT 0,
                captain_pet_id INTEGER,
                member_pet_ids TEXT,
                status TEXT DEFAULT 'idle',
                last_produced_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(owner_user_id, facility_type),
                FOREIGN KEY (owner_user_id) REFERENCES users(id)
            )
        """)

        # ========== 官方算力服务目录 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS official_compute_services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                service_key TEXT UNIQUE NOT NULL,
                service_name TEXT NOT NULL,
                description TEXT,
                unit_cost INTEGER DEFAULT 1,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # ========== 用户算力余额表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_compute_balance (
                user_id INTEGER PRIMARY KEY,
                balance INTEGER DEFAULT 0,
                total_purchased INTEGER DEFAULT 0,
                total_consumed INTEGER DEFAULT 0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # ========== 算力交易记录表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS compute_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                tx_type TEXT NOT NULL,
                amount INTEGER NOT NULL,
                balance_after INTEGER NOT NULL,
                service_key TEXT,
                detail TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # 初始化官方算力服务目录
        cur.execute("SELECT COUNT(*) as cnt FROM official_compute_services")
        if cur.fetchone()["cnt"] == 0:
            default_services = [
                ("multimodal_image", "多模态图像生成", "调用官方图像生成模型", 50),
                ("multimodal_audio", "音频合成", "调用官方音频合成模型", 30),
                ("cloud_finetune", "云端GPU微调", "使用官方GPU资源微调模型", 500),
                ("large_simulation", "大规模仿真", "使用官方算力运行复杂仿真", 200),
                ("vision_analysis", "高级视觉分析", "调用官方多模态模型分析图像", 20),
            ]
            for key, name, desc, cost in default_services:
                cur.execute("""
                    INSERT INTO official_compute_services
                    (service_key, service_name, description, unit_cost, is_active)
                    VALUES (?, ?, ?, ?, 1)
                """, (key, name, desc, cost))

        # ========== 蜂群待处理任务表 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS swarm_pending_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT UNIQUE NOT NULL,
                conversation_id INTEGER,
                user_id INTEGER NOT NULL,
                commander_id TEXT,
                executor_id TEXT,
                user_text TEXT,
                steps TEXT,
                results TEXT,
                done_steps TEXT,
                retry_count INTEGER DEFAULT 0,
                is_draft INTEGER DEFAULT 0,
                cancelled INTEGER DEFAULT 0,
                no_plan INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (conversation_id) REFERENCES conversations(id)
            )
        """)

        # 加 supervisor_id 字段（v0.17.0）
        _ensure_column(cur, "swarm_pending_tasks", "supervisor_run_id", "INTEGER")
        _ensure_column(cur, "swarm_pending_tasks", "supervisor_id", "TEXT")


        # ========== 蜂群审核日志表（v0.15.0 从 swarm_service 收编） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS swarm_reviews (
                step_type TEXT,  -- v0.17.0 区分 command / harness

                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                conversation_id INTEGER,
                step_id INTEGER,
                command TEXT,
                exec_status TEXT,
                review_result TEXT,
                review_reason TEXT,
                output_preview TEXT,
                created_at TEXT NOT NULL
            )
        """)

        # ========== 意图误判反馈表（v0.14.1 从 swarm_service 收编） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS intent_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                task_id TEXT,
                original_input TEXT NOT NULL,
                feedback_type TEXT NOT NULL DEFAULT 'false_positive',
                note TEXT,
                created_at TEXT NOT NULL
            )
        """)

        # ========== 经验库：交互模式表（v0.17.0） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS interaction_patterns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL DEFAULT 'general',
                pattern_key TEXT NOT NULL,
                pattern_type TEXT NOT NULL,
                context_signature TEXT NOT NULL,
                role TEXT,
                evidence TEXT,
                confidence REAL DEFAULT 0.5,
                hit_count INTEGER DEFAULT 0,
                success_count INTEGER DEFAULT 0,
                fail_count INTEGER DEFAULT 0,
                distinct_user_count INTEGER DEFAULT 0,
                last_hit_at TEXT,
                last_success_at TEXT,
                status TEXT DEFAULT 'active',
                source_task_id TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_patterns_key_sig ON interaction_patterns(domain, pattern_key, context_signature)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_patterns_domain_type ON interaction_patterns(domain, pattern_type, status)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_patterns_updated ON interaction_patterns(updated_at)")

        # ========== 经验库：领域注册表（v0.17.0） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS domains (
                domain TEXT PRIMARY KEY,
                pattern_count INTEGER DEFAULT 0,
                active INTEGER DEFAULT 0,
                activated_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("INSERT OR IGNORE INTO domains (domain, active) VALUES ('dev', 0)")
        cur.execute("INSERT OR IGNORE INTO domains (domain, active) VALUES ('image', 0)")
        cur.execute("INSERT OR IGNORE INTO domains (domain, active) VALUES ('ecommerce', 0)")
        cur.execute("INSERT OR IGNORE INTO domains (domain, active) VALUES ('game', 0)")
        cur.execute("INSERT OR IGNORE INTO domains (domain, active) VALUES ('general', 1)")
        # ========== 项目库：分片表（v0.17.0） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS project_docs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_file TEXT NOT NULL,
                section_title TEXT,
                section_path TEXT,
                section_level INTEGER DEFAULT 2,
                chunk_index INTEGER DEFAULT 0,
                content TEXT NOT NULL,
                embedding BLOB,
                content_hash TEXT,
                freshness_score REAL DEFAULT 1.0,
                status TEXT DEFAULT 'active',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        _ensure_column(cur, "project_docs", "user_id", "INTEGER DEFAULT 0")

        cur.execute("CREATE INDEX IF NOT EXISTS idx_pdocs_source ON project_docs(source_file)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_pdocs_hash ON project_docs(content_hash)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_pdocs_status ON project_docs(status)")

        # ========== 项目库：源文件元数据表（v0.17.0） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS project_docs_meta (
                source_file TEXT PRIMARY KEY,
                source_version TEXT,
                chunk_count INTEGER DEFAULT 0,
                file_hash TEXT,
                imported_at TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # ========== 执行笔记表（v0.17.0） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS execution_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT,
                user_id INTEGER,
                user_input TEXT NOT NULL,
                summary TEXT,
                outcome TEXT DEFAULT 'success',
                steps_digest TEXT,
                embedding BLOB,
                content_hash TEXT,
                status TEXT DEFAULT 'active',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_exnotes_hash ON execution_notes(content_hash)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_exnotes_task ON execution_notes(task_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_exnotes_status ON execution_notes(status)")
        # ========== 附件表（v0.17.0） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS attachments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_id TEXT UNIQUE NOT NULL,
                user_id INTEGER NOT NULL,
                original_name TEXT,
                stored_path TEXT NOT NULL,
                mime_type TEXT,
                size_bytes INTEGER DEFAULT 0,
                kind TEXT DEFAULT 'file',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_attach_user ON attachments(user_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_attach_fileid ON attachments(file_id)")

        # ========== 自主模式运行记录表（v0.18.0） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS supervisor_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                conversation_id INTEGER NOT NULL,
                supervisor_id TEXT,
                goal TEXT NOT NULL,
                status TEXT DEFAULT 'running',
                current_round INTEGER DEFAULT 0,
                max_rounds INTEGER DEFAULT 5,
                credits_used INTEGER DEFAULT 0,
                history TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                finished_at TEXT
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_suprun_user ON supervisor_runs(user_id)")
        _ensure_column(cur, "supervisor_runs", "task_type", "TEXT")
        _ensure_column(cur, "supervisor_runs", "lease_owner", "TEXT")
        _ensure_column(cur, "supervisor_runs", "lease_until", "TEXT")
        _ensure_column(cur, "supervisor_runs", "heartbeat_at", "TEXT")
        _ensure_column(cur, "supervisor_runs", "deadline_at", "TEXT")
        _ensure_column(cur, "supervisor_runs", "parent_run_id", "INTEGER DEFAULT NULL")
        _ensure_column(cur, "supervisor_runs", "retry_count", "INTEGER DEFAULT 0")
        _ensure_column(cur, "supervisor_runs", "budget_tokens", "INTEGER DEFAULT 0")
        _ensure_column(cur, "supervisor_runs", "file_scope", "TEXT")
        _ensure_column(cur, "supervisor_runs", "root_run_id", "INTEGER DEFAULT NULL")
        _ensure_column(cur, "supervisor_runs", "role", "TEXT DEFAULT 'root'")
        _ensure_column(cur, "supervisor_runs", "depth", "INTEGER DEFAULT 0")
        _ensure_column(cur, "supervisor_runs", "result", "TEXT")
        _ensure_column(cur, "supervisor_runs", "cancel_requested", "INTEGER DEFAULT 0")

        # ========== 执行步骤日志（P0-1）与副作用幂等（P0-3） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS run_steps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                step_id TEXT NOT NULL,
                tool_id TEXT,
                status TEXT DEFAULT 'pending',
                attempt INTEGER DEFAULT 0,
                input_hash TEXT,
                idempotency_key TEXT,
                lease_owner TEXT,
                lease_until TEXT,
                output_ref TEXT,
                error TEXT,
                started_at TEXT,
                finished_at TEXT,
                UNIQUE (run_id, step_id)
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_run_steps_run ON run_steps(run_id, id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_run_steps_status ON run_steps(status, lease_until)")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS tool_effects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                idempotency_key TEXT UNIQUE NOT NULL,
                tool_id TEXT,
                result_json TEXT,
                created_at TEXT
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS fs_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                path TEXT NOT NULL,
                sha256 TEXT,
                observed_at TEXT,
                UNIQUE (run_id, path)
            )
        """)

        # ========== 审批（P2-1） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS approvals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                step_id TEXT NOT NULL,
                tool_id TEXT,
                decision TEXT DEFAULT 'pending',
                scope TEXT DEFAULT 'once',
                created_at TEXT,
                decided_at TEXT,
                UNIQUE (run_id, step_id)
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_approvals_run ON approvals(run_id, id)")

        # ========== 文件检查点（P2-2） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS file_checkpoints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                step_id TEXT,
                path TEXT NOT NULL,
                backup_path TEXT,
                sha_before TEXT,
                created_at TEXT,
                UNIQUE (run_id, step_id, path)
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_checkpoints_run ON file_checkpoints(run_id, id)")

        # ========== A0: LLM 消息日志（append-only，与 messages 双写） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                run_id INTEGER,
                seq INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT,
                tool_calls TEXT,
                tool_call_id TEXT,
                created_at TEXT,
                compacted INTEGER DEFAULT 0,
                UNIQUE (conversation_id, seq)
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_agent_messages_conv ON agent_messages(conversation_id, seq)")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_todos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                run_id INTEGER NOT NULL DEFAULT 0,
                items_json TEXT NOT NULL,
                updated_at TEXT,
                UNIQUE (conversation_id, run_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                conversation_id INTEGER,
                goal TEXT NOT NULL,
                status TEXT DEFAULT 'active',
                max_rounds INTEGER DEFAULT 10,
                rounds_done INTEGER DEFAULT 0,
                budget_tokens INTEGER DEFAULT 200000,
                next_run_at TEXT,
                last_run_id INTEGER,
                created_at TEXT,
                updated_at TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS tool_usage_daily (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                tool_id TEXT NOT NULL,
                day TEXT NOT NULL,
                calls INTEGER DEFAULT 0,
                success INTEGER DEFAULT 0,
                last_at TEXT,
                UNIQUE (user_id, tool_id, day)
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_tool_usage_day ON tool_usage_daily(day, tool_id)")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                run_id INTEGER,
                question TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                answer TEXT,
                created_at TEXT,
                answered_at TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_pending_tools (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                step_id TEXT,
                tool_call_id TEXT,
                tool_id TEXT,
                args TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT,
                UNIQUE (run_id, step_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_summary (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                covered_until_id INTEGER,
                summary TEXT,
                created_at TEXT,
                summary_message_id INTEGER,
                tokens_before INTEGER,
                tokens_after INTEGER,
                reason TEXT,
                UNIQUE (conversation_id)
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS conversation_summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                level INTEGER NOT NULL DEFAULT 1,
                range_start_id INTEGER,
                range_end_id INTEGER,
                summary TEXT,
                source_message_ids TEXT,
                parent_summary_id INTEGER,
                created_at TEXT,
                UNIQUE (conversation_id, level, range_start_id, range_end_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS agent_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                run_id INTEGER NOT NULL DEFAULT 0,
                parent_task_id INTEGER,
                root_goal TEXT,
                title TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                owner TEXT,
                depends_on_json TEXT,
                artifacts_json TEXT,
                verification_json TEXT,
                retry_count INTEGER DEFAULT 0,
                failure_type TEXT,
                next_action TEXT,
                fingerprint TEXT,
                created_at TEXT,
                updated_at TEXT,
                UNIQUE(conversation_id, run_id, fingerprint)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS conversation_checkpoints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                run_id INTEGER NOT NULL DEFAULT 0,
                goal TEXT,
                summary TEXT,
                constraints_json TEXT,
                decisions_json TEXT,
                completed_json TEXT,
                in_progress_json TEXT,
                blocked_json TEXT,
                open_questions_json TEXT,
                artifacts_json TEXT,
                next_actions_json TEXT,
                covered_until_message_id INTEGER,
                version INTEGER DEFAULT 1,
                updated_at TEXT,
                UNIQUE (conversation_id, run_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS ops_inspections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER,
                started_at TEXT,
                finished_at TEXT,
                scope TEXT,
                overall_status TEXT,
                p0_count INTEGER DEFAULT 0,
                p1_count INTEGER DEFAULT 0,
                raw_json TEXT,
                created_at TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS ops_findings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                inspection_id INTEGER,
                fingerprint TEXT NOT NULL UNIQUE,
                severity TEXT NOT NULL,
                node TEXT,
                category TEXT,
                message TEXT,
                evidence TEXT,
                status TEXT DEFAULT 'open',
                first_seen TEXT,
                last_seen TEXT,
                owner TEXT,
                next_action TEXT,
                resolved_at TEXT
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_ops_findings_status ON ops_findings(status, severity)")

        # ========== 任务执行轨迹（run_trace，P3-C1） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS run_trace (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                conversation_id INTEGER,
                seq INTEGER NOT NULL,
                level INTEGER DEFAULT 1,
                event_type TEXT,
                tool TEXT,
                status TEXT,
                content TEXT,
                duration_ms INTEGER DEFAULT 0,
                extra TEXT,
                created_at TEXT
            )
        """)
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_run_trace_seq ON run_trace(run_id, seq)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_run_trace_run ON run_trace(run_id, id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_run_trace_time ON run_trace(created_at)")

        # ========== 测试快照 / 产物（run_artifacts） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS run_artifacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER,
                conversation_id INTEGER,
                kind TEXT,
                path TEXT,
                name TEXT,
                meta TEXT,
                created_at TEXT
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_run_artifacts_run ON run_artifacts(run_id, id)")

        # ========== P2 协议层：能力登记 / 异步调用 / 规则包 / 空投 / 同步回执 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS api_registry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tool_id TEXT NOT NULL,
                name TEXT,
                description TEXT,
                provider_node TEXT DEFAULT 'node-A',
                endpoint TEXT NOT NULL,
                method TEXT DEFAULT 'POST',
                task_mode TEXT DEFAULT 'sync',
                params_schema TEXT,
                unit_price REAL DEFAULT 0,
                price_unit TEXT DEFAULT 'seed_credits',
                provider_pubkey TEXT,
                provider_signature TEXT,
                total_calls INTEGER DEFAULT 0,
                success_calls INTEGER DEFAULT 0,
                avg_latency_ms INTEGER DEFAULT 0,
                status TEXT DEFAULT 'active',
                origin_node TEXT,
                hlc_ts TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_api_registry_tool ON api_registry(tool_id)")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS api_call_outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT UNIQUE NOT NULL,
                tool_id TEXT NOT NULL,
                provider_node TEXT,
                params TEXT,
                context_hash TEXT,
                tool_version_snapshot TEXT,
                status TEXT DEFAULT 'pending',
                retries INTEGER DEFAULT 0,
                next_retry_at TEXT,
                last_error TEXT,
                result TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_api_outbox_status ON api_call_outbox(status, next_retry_at)")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS rule_packs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                version TEXT,
                author TEXT,
                rules_json TEXT,
                signature TEXT,
                status TEXT DEFAULT 'draft',
                origin_node TEXT,
                hlc_ts TEXT,
                created_at TEXT
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS airdrop_batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_no TEXT UNIQUE,
                total_amount REAL DEFAULT 0,
                per_user REAL DEFAULT 0,
                status TEXT DEFAULT 'pending',
                created_at TEXT,
                executed_at TEXT
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS sync_received (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_node TEXT NOT NULL,
                table_name TEXT NOT NULL,
                record_id TEXT NOT NULL,
                hlc_ts TEXT,
                payload TEXT,
                applied INTEGER DEFAULT 0,
                created_at TEXT
            )
        """)
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_sync_received_key ON sync_received(source_node, table_name, record_id, hlc_ts)")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_daily_quotas (
                user_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                llm_calls INTEGER DEFAULT 0,
                api_cost_usd REAL DEFAULT 0,
                scheduled_runs INTEGER DEFAULT 0,
                comfyui_calls INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, date)
            )
        """)

        # ========== 异步任务池（P2） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS async_task_pool (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                handle TEXT UNIQUE NOT NULL,
                tool_id TEXT NOT NULL,
                params TEXT,
                status TEXT DEFAULT 'submitted',
                progress INTEGER DEFAULT 0,
                result TEXT,
                error TEXT,
                run_id INTEGER,
                conversation_id INTEGER,
                user_id INTEGER,
                created_at TEXT,
                updated_at TEXT,
                finished_at TEXT,
                expires_at TEXT
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_async_pool_status ON async_task_pool(status, updated_at)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_async_pool_run ON async_task_pool(run_id)")

        # ========== LLM 用量 / 缓存命中（A1） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS llm_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT,
                user_id INTEGER,
                conversation_id INTEGER,
                model TEXT,
                purpose TEXT,
                prompt_tokens INTEGER DEFAULT 0,
                completion_tokens INTEGER DEFAULT 0,
                total_tokens INTEGER DEFAULT 0,
                cached_tokens INTEGER DEFAULT 0,
                prefix_hash TEXT,
                created_at TEXT
            )
        """)
        _ensure_column(cur, "llm_usage", "prefix_hash", "TEXT")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_llm_usage_user ON llm_usage(user_id, created_at)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_llm_usage_time ON llm_usage(created_at)")


        # ========== 积分库（v0.20） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS credit_pool (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount REAL NOT NULL,
                source TEXT,
                created_at TEXT
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_credit_pool_time ON credit_pool(created_at)")


        # ========== 索引 ==========
        # 云宠战役
        cur.execute("CREATE INDEX IF NOT EXISTS idx_yunchong_owner_status ON yunchong_tasks(owner_user_id, status)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_yunchong_batch ON yunchong_tasks(batch_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_yunchong_expires ON yunchong_tasks(expires_at)")
        # 记忆库
        cur.execute("CREATE INDEX IF NOT EXISTS idx_memory_task ON safety_memory(task_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_memory_hash ON safety_memory(content_hash)")
        # 记忆库新增：按用户+类型检索（v0.16.0）
        cur.execute("CREATE INDEX IF NOT EXISTS idx_memory_user_type ON safety_memory(user_id, memory_type)")
        # 蜂群待处理任务
        cur.execute("CREATE INDEX IF NOT EXISTS idx_swarm_pending_task ON swarm_pending_tasks(task_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_swarm_pending_status ON swarm_pending_tasks(status)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_swarm_pending_conv ON swarm_pending_tasks(conversation_id)")
        # 蜂群审核日志
        cur.execute("CREATE INDEX IF NOT EXISTS idx_swarm_reviews_task ON swarm_reviews(task_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_swarm_reviews_time ON swarm_reviews(created_at)")
        # 蜂群审核日志新增：按会话查询（v0.16.0）
        cur.execute("CREATE INDEX IF NOT EXISTS idx_swarm_reviews_conversation ON swarm_reviews(conversation_id)")

        # ========== task_feedback（v0.39.0）：反馈信号机制 ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS task_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                conversation_id INTEGER,
                task_source TEXT NOT NULL,
                feedback_type TEXT NOT NULL,
                rating TEXT,
                reason_tag TEXT,
                reason_text TEXT,
                task_snapshot TEXT NOT NULL,
                result_snapshot TEXT NOT NULL,
                metadata TEXT,
                weight REAL DEFAULT 1.0,
                is_latest INTEGER DEFAULT 1,
                task_alive INTEGER DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_feedback_task ON task_feedback(task_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_feedback_user ON task_feedback(user_id, created_at)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_feedback_rating ON task_feedback(rating, created_at)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_feedback_reason ON task_feedback(reason_tag)")
        from core.quiet import boot
        boot("[db] task_feedback 表就绪")

        # ========== P0-B: 商业化卡密与付费墙（v0.50.0） ==========
        cur.execute("""
            CREATE TABLE IF NOT EXISTS license_keys (
                key_code TEXT PRIMARY KEY,
                key_type TEXT,
                duration_days INTEGER,
                seed_reward_total REAL,
                seed_reward_daily REAL,
                status TEXT DEFAULT 'unused',
                banned_at TEXT,
                ban_reason TEXT,
                created_at TEXT
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS device_bindings (
                user_id INTEGER,
                device_fingerprint TEXT,
                license_key TEXT,
                activated_at TEXT,
                expire_at TEXT,
                PRIMARY KEY (user_id, device_fingerprint)
            )
        """)
        _ensure_column(cur, "license_keys", "banned_at", "TEXT")
        _ensure_column(cur, "license_keys", "ban_reason", "TEXT")
        _ensure_column(cur, "license_keys", "used_at", "TEXT")
        _ensure_column(cur, "license_keys", "used_by", "INTEGER")
        _ensure_column(cur, "license_keys", "device_fp", "TEXT")
        _ensure_column(cur, "device_bindings", "license_key", "TEXT")

        cur.execute("CREATE INDEX IF NOT EXISTS idx_device_bindings_key ON device_bindings(license_key)")
        try:
            cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_device_bindings_license_unique ON device_bindings(license_key)")
        except Exception as _e_uniq:
            print("[db] device_bindings 卡密唯一索引创建失败（可能已有重复绑定）: " + str(_e_uniq))

        cur.execute("""
            CREATE TABLE IF NOT EXISTS exec_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                device_fp TEXT,
                task_hash TEXT,
                allowed INTEGER,
                reason TEXT,
                created_at TEXT NOT NULL
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_exec_audit_user ON exec_audit(user_id, created_at)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_exec_audit_time ON exec_audit(created_at)")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS system_config (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TEXT
            )
        """)
        from core.quiet import boot
        boot("[db] 商业化卡密 + 执行审计 + 系统配置表就绪")

    _INIT_DONE = True

if __name__ == '__main__':
    init_db()
    print("Database initialized successfully.")
