# SASES Version Matrix

Last updated: 2026-12-05

## Canonical protocol

- schema_version: 24
- credit_protocol: sases-credit-v1

A node is compatible when schema_version and credit_protocol match. The version label is informational and may drift during a rolling deploy.

## Current nodes

| Node | Address | Version | Schema | Tables | Role |
|---|---|---|---|---|---|
| HZ | hz.example | hq97 | 24 | 154 | single writer / fence leader |
| peer | peer.example | hq97 | 24 | 142 | read-only |
| third.example | third.example:8001 | hq98 | 24 | 141 | read-only / receiver |

## Current third.example image and rollback

- running: `docker_sases_1` = `docker_sases:unified-a7fa3e1`
- kept container: `docker_sases_old_a7` = `docker_sases:unified-b83f43c`
- backup image: `sases-unified-backup:202612051631`

## Known drift

- HZ/peer are hq97; third.example is hq98.
- Do not treat the version label as the compatibility gate.
- Do not reinstall HZ/peer solely to align labels.
- Align during the next planned maintenance window, with backup and rollback.

## Deploy rule

1. Check schema_version and credit_protocol first.
2. Deploy canary to third.example.
3. Deploy peer.
4. Deploy HZ last.
5. Verify /health, /hive/fence, /hive/reconcile before declaring success.
