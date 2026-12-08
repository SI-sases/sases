# SASES MCP (open-source subset)

A small, platform-neutral MCP server for SASES health, runs, approvals and
feedback.

This directory intentionally excludes:

```text
credits / seed / ledger / accounts
HQ campaign business tools
private node credentials
```

## Tools

```text
sases_health
sases_version
sases_feedback_list
sases_recent_runs
sases_approvals_list
sases_approval_decide
sases_run_cancel
sases_run_pause
sases_run_resume
sases_task_create
sases_run_status
```

Resources:

```text
sases://runs/{run_id}
```

## Local stdio

```bash
python mcp_server.py
```

Client config:

```json
{
  "mcpServers": {
    "sases": {
      "command": "python",
      "args": ["/path/to/sases-mcp/mcp_server.py"],
      "env": {
        "SASES_HQ_URL": "http://127.0.0.1:8001",
        "SASES_HQ_TOKEN": "replace-with-a-user-token"
      }
    }
  }
}
```

## HTTP

```bash
uvicorn mcp_http:app --host 127.0.0.1 --port 8098
```

```text
GET  /health
POST /mcp
```

Optional:

```text
SASES_MCP_HTTP_TOKEN=...
Authorization: Bearer ...
```

## Security

- Read-only tools need no write scope.
- `sases_approval_decide` requires an explicit decision.
- `sases_task_create` only creates a proposed run; it does not execute.
- Never put tokens in tool arguments or logs.
- The HTTP transport is local-first; add TLS/OAuth before exposing it publicly.

## Audit

Tool calls are appended to:

```text
data/mcp_audit.jsonl
```

with argument keys and a short hash, never raw arguments.

## Platform support

The server uses standard MCP stdio and JSON-RPC. It is not DSH-specific:

```text
Claude Desktop / Claude Code
Cursor
Cline
Continue
Windsurf
Zed
DSH
custom clients
```

## License

MIT. See `LICENSE`.
