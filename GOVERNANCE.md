# Governance

SASES is maintained by the SI-sases maintainers. This document describes how
decisions are made; it does not change the MIT license.

## Roles

- **Contributor** — submits issues, docs, tests, or code.
- **Reviewer** — can review and approve in a defined area (core, client, MCP,
  security, docs).
- **Maintainer** — merges, releases, manages branch protection and security
  reports.

New reviewers are added by maintainer consensus after sustained, high-quality
contributions. Reviewers can be removed for inactivity or policy violations.

## Decision making

- Routine fixes: lazy consensus in the PR.
- User-facing behavior, new adapters, or permission changes: a short design
  issue or RFC, then maintainer consensus.
- Security and data-loss risks: security reviewer has a veto until resolved.
- If consensus cannot be reached, maintainers decide and record the reason in
  the issue/PR.

## Review and merge gates

| Area | Approval | Extra gate |
|---|---|---|
| Docs | 1 reviewer | link/markdown check |
| Core bug fix | 1 reviewer | tests |
| MCP tool/adapter | MCP reviewer + 1 maintainer | contract test, secret scan |
| Permission/approval | 2 reviewers incl. security | threat note |
| Client release | 1 maintainer | clean-zip smoke + checksum |

Branch protection should require the relevant CI checks and at least one
approval. Docs-only PRs may be fast-tracked with one docs reviewer; they must
not touch runtime code or secrets.

## Releases

- Semantic versioning; release notes in `CHANGELOG.md`.
- Each client artifact has a SHA-256 checksum.
- A previous version remains available for rollback.
- Hot updates must preserve the update manifest and signature/checksum path.

## Changes to this document

Open a PR with the rationale. Maintainer consensus is required.
