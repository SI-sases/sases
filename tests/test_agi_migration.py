import sqlite3

from agi import incidents, retry_ledger


def test_incident_schema_migration_is_idempotent(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "agi.db"))
    conn.execute(
        "CREATE TABLE agi_incidents (id INTEGER PRIMARY KEY AUTOINCREMENT, agent_id TEXT NOT NULL, "
        "node_id TEXT, goal TEXT, failure_type TEXT, error TEXT, trace_id TEXT, status TEXT, "
        "attempts INTEGER, repair_plan TEXT, created_at INTEGER, updated_at INTEGER, closed_at INTEGER)"
    )
    incidents.ensure_schema(conn)
    incidents.ensure_schema(conn)
    cols = {row[1] for row in conn.execute("PRAGMA table_info(agi_incidents)")}
    for name in ("escalation_id", "correlation_id", "parent_agent_id", "conversation_id",
                 "retry_budget", "sub_attempts", "main_attempts", "optimize_attempts",
                 "terminal_reason"):
        assert name in cols
    retry_ledger.ensure_schema(conn)
    retry_ledger.ensure_schema(conn)
    assert conn.execute(
        "SELECT name FROM sqlite_master WHERE name='agi_retry_ledger'").fetchone()
    conn.close()
