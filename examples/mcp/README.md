# SASES MCP client examples

All clients use the same server and the same `mcpServers` payload.

```json
{
  "mcpServers": {
    "sases": {
      "command": "python",
      "args": ["C:/path/to/sases/skills/sases-control/mcp_server.py"],
      "env": {
        "SASES_HQ_URL": "http://127.0.0.1:8001",
        "SASES_HQ_TOKEN": "replace-with-a-user-token"
      }
    }
  }
}
```

Use `SASES_HQ_TOKEN` only for user-data tools. `sases_health` and
`sases_version` work without a token.

## Where to put it

| Client | Configuration |
|---|---|
| Claude Desktop | `claude_desktop_config.json` |
| Claude Code | its MCP server settings |
| Cursor | its MCP settings JSON |
| Cline | its MCP server settings |
| Continue | its MCP server settings |
| Windsurf | its MCP server settings |
| DSH | its MCP/plugin configuration |
| Custom client | stdin/stdout JSON-RPC |

The exact file location is client-version specific; the JSON shape is the same.

## Remote HTTP

For clients that support a URL instead of a local command:

```text
POST http://127.0.0.1:8098/mcp
Authorization: Bearer <SASES_MCP_HTTP_TOKEN>
```

Start it with:

```bash
uvicorn skills.sases-control.mcp_http:app --host 127.0.0.1 --port 8098
```

## Read-only first

Start with:

```text
sases_health
sases_version
sases_approvals_list
sases_recent_runs
sases_run_status
resources/read sases://runs/{run_id}
```

Do not give a client write tools until you have reviewed its permissions.
