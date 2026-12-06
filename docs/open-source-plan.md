# SASES open-source plan

Decision:

- Public core: Apache-2.0 (or AGPL-3.0 only after legal review).
- Desktop: separate GPLv3 repository because PyQt6 is GPLv3/commercial.
- Mobile/PWA: in the public core repository while it remains a PWA.
- Credits: private `sases-cloud` service, reached through `EntitlementPort`.
- Hive: public client/protocol; private production topology and operator keys.

Repository split:

| Repository | Visibility | Contents |
|---|---|---|
| `sases-community` | public | core, server, PWA, mobile/PWA, docs, tests |
| `sases-desktop` | public | PyQt6 desktop, GPLv3 |
| `sases-cloud` | private | credits, CDK, settlement, risk, admin |
| `sases-infra` | private | Hive topology, env, systemd, backups |
| `sases-hive-spec` | optional public | protocol and signed-transfer specification |

Before creating any public repository:

1. Remove secrets and user data from history.
2. Split credits behind `EntitlementPort`.
3. Decide PySide6 migration or keep desktop GPLv3.
4. Add LICENSE, NOTICE, SECURITY.md, CONTRIBUTING.md.
5. Create a clean repository; do not publish the current production history.
