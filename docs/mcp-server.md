# SASES MCP Server (read-only)

SASES exposes a standard MCP stdio server. It is not DSH-specific.

Any MCP-capable client can connect:

```text
Claude Desktop / Claude Code
Cursor
Cline
Continue
Windsurf
Zed
DSH
custom Python/Node client
```

## Client examples

See `examples/mcp/README.md` and `examples/mcp/mcpServers.json`.

## Server file

```text
skills/sases-control/mcp_server.py
```

Protocol: JSON-RPC 2.0 over stdin/stdout, MCP `2024-11-05`.

## Configuration

Use the client's normal `mcpServers` format. The payload is the same; only the
config file location differs per platform.

```json
{
  "mcpServers": {
    "sases": {
      "command": "python",
      "args": ["/path/to/sases/skills/sases-control/mcp_server.py"],
      "env": {
        "SASES_HQ_URL": "http://127.0.0.1:8001",
        "SASES_HQ_TOKEN": "replace-with-a-user-token"
      }
    }
  }
}
```

`SASES_HQ_TOKEN` is a SASES user token. Tools that read user data require it;
`sases_health` and `sases_version` do not.

## Read-only tools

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

`sases_task_create` only creates a proposed run; it does not execute it.

`sases_approval_decide` is high risk and requires an explicit decision. It does
not allow automatic approval.

Existing HQ tools remain:

```text
sases_list_campaigns
sases_create_campaign
sases_approve_campaign
sases_list_tasks
```

The current server is read-first. Write/approval/deploy tools must be added
separately with approval and audit.

## HTTP transport

Remote clients can use `skills/sases-control/mcp_http.py`:

```bash
uvicorn skills.sases-control.mcp_http:app --host 127.0.0.1 --port 8098
```

```text
GET  /health
POST /mcp
```

Optional auth:

```text
SASES_MCP_HTTP_TOKEN=...
Authorization: Bearer ...
```

This is a minimal JSON-RPC POST transport; SSE fallback is not implemented yet.

## Manual test

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{}}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  | python skills/sases-control/mcp_server.py
```

## Resources

Template:

```text
sases://runs/{run_id}
```

Methods:

```text
resources/templates/list
resources/list
resources/read
```

Read example:

```text
resources/read  uri = sases://runs/575
```

Returns the same read-only run status as `sases_run_status`.

## Audit

Every tool call is appended to:

```text
data/mcp_audit.jsonl
```

Override:

```text
SASES_MCP_AUDIT_PATH=...
SASES_MCP_AUDIT_MAX_BYTES=5242880
```

When the file reaches the limit it rotates to `.1`.

Only argument keys and a short hash are stored; raw arguments are not.

## Client notes

- Claude Desktop: use its `claude_desktop_config.json`.
- Cursor: use its MCP settings file.
- Cline / Continue / Windsurf: use their MCP server settings.
- DSH: use its MCP/plugin configuration.

Do not put DSH-only fields in the server. The server must stay platform-neutral.

## Next

```text
[ ] Streamable HTTP transport
[ ] OAuth / Bearer / mTLS
[ ] task create/status/cancel
[ ] approval bridge
[ ] execution history resources
[ ] per-client audit
```
