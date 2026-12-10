# Claude / MCP client example

Copy this into your local Claude configuration. Every value below is a placeholder — replace only the path and the host, and keep tokens out of Git.

## 1. Set the token in your environment

```bash
export SASES_HQ_URL="https://your-sases.example.com"
export SASES_HQ_TOKEN="your-token-from-a-local-secret-store"
```

If your MCP client does not inherit the shell environment, put the token in the client's local config file instead. That file must stay outside Git or be listed in `.gitignore`.

## 2. Client configuration

```json
{
  "mcpServers": {
    "sases": {
      "command": "python",
      "args": ["/absolute/path/to/skills/sases-control/mcp_server.py"],
      "env": {
        "SASES_HQ_URL": "https://your-sases.example.com",
        "SASES_HQ_TOKEN": "SET_IN_LOCAL_CONFIG_ONLY"
      }
    }
  }
}
```

For Claude Desktop, save this as `claude_desktop_config.json` in your local application-support directory and restart the app. For Claude Code or another JSON-configured client, add the `sases` entry under `mcpServers` in that client's local config.

## 3. Verify

Ask the client to list MCP tools. You should see:

```text
sases_list_campaigns
sases_create_campaign
sases_approve_campaign
sases_list_tasks
```

If the server is not listed, check that the path to `mcp_server.py` is absolute and that the environment variables reach the process.

## Rules

- Never commit a real token, even in a "temporary" config.
- Create first, approve before execution.
- Do not operate accounts you are not authorized to use.
