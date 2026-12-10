# Security Policy

## Reporting a vulnerability

Do **not** open a public issue for a vulnerability.

Report privately by email to the maintainer address listed on the repository
profile, or by GitHub private vulnerability reporting if enabled. Include:

- affected version/commit;
- reproduction steps;
- impact;
- whether a token, path traversal, approval bypass, or remote execution is
  involved;
- a minimal proof of concept, with secrets removed.

We will acknowledge within 2 business days and aim to provide a remediation
plan within 7 days.

## Secrets

Never commit:

- `.env`
- `users.db` / `data/`
- `client_config.json`
- `data/link_hub.token` or any node token
- API keys, SMTP credentials, signing keys
- screenshots containing tokens or personal data

If a secret is committed, rotate it immediately; removing the commit is not
enough.

## MCP and remote control

MCP tools can create and approve work. Treat tokens as privileged:

- use a per-node, least-privilege token;
- keep `create` and `approve` separate;
- require a human decision for destructive actions;
- do not expose the SASES port directly to the public internet;
- do not let an MCP client approve its own task without an explicit policy.

## Supported versions

Security fixes target the latest release and the previous release. Older
self-hosted installs may need to upgrade to the latest client package.

## Disclosure

We will credit reporters who want credit, after a fix is available.
