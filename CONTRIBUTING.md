# Contributing to SASES

Thanks for helping. SASES is MIT-licensed; by contributing you agree your
contribution is licensed under the same terms.

## Before you start

- Small fix: open a PR directly.
- New capability, adapter, or MCP tool: open an issue/Proposal first.
- Security issue: do **not** open a public issue; follow [SECURITY.md](SECURITY.md).
- Do not include real tokens, API keys, user data, databases, or screenshots
  containing secrets.

## Development setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests -q --ignore=tests/ui
```

For a client smoke test:

```bash
python scripts/run_forever.py
# open http://127.0.0.1:8001/static/index.html
```

## What we review

| Change | Required review | Required checks |
|---|---|---|
| Docs only (`docs`, `*.md`) | 1 maintainer, target 24h | markdown/link sanity |
| Bug fix / small backend | 1 maintainer | `pytest` |
| New MCP tool / adapter | MCP reviewer + 1 maintainer | contract test + `pytest` |
| Permission/approval change | 2 reviewers incl. security | tests + explicit threat note |
| Client packaging | 1 maintainer | clean-zip smoke |

## PR rules

1. Keep the change focused; do not mix refactor and behavior change.
2. Add or update a test when behavior changes.
3. Update docs when a public tool, parameter, or permission changes.
4. Never commit `.env`, `users.db`, tokens, `client_config.json`, or `data/`.
5. Include exact commands and output used to verify.
6. If UI changes, include a real-browser screenshot or a short recording.
7. If MCP changes, list tool names, input schema, permission, and approval
   behavior.

Use the PR template. A maintainer may ask for a smaller PR or a design issue
before review.

## MCP and adapter contributions

Put examples under `skills/<name>/` and include:

- `SKILL.md` — what it does, inputs, outputs, failure modes.
- `mcp.json.example` — placeholders only.
- `adapter.py` / `mcp_server.py` — implementation.
- `tests/` — at least one contract test for each exposed tool.

Never commit a real token. Use environment variables or a local, untracked
config file. `approve` and `execute` must remain separate actions; read-only
tools do not require approval.

## Commit and PR titles

Prefer Conventional Commits:

```text
feat: add ...
fix: correct ...
docs: explain ...
test: cover ...
chore: ...
```

## Review SLA

Maintainers aim for:

- docs: first response within 1 business day;
- code: first review within 3 business days;
- security: within 1 business day, privately.

If a PR is inactive for 30 days after a review request, it may be closed;
it can be reopened when updated.

## Community

Be respectful. See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
