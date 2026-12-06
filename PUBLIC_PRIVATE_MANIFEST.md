# Public / private boundary manifest

Status: **not approved for public release**.

## Public community (allowed)

- accounts, auth, conversations, messages
- groups and group tasks without credit settlement
- model configuration and agent runtime
- PWA / static UI
- free marketplace listings (no credit orders)
- Hive protocol documentation (in `sases-hive-spec`, not server code)

## Private cloud (must not ship in community)

### Credit services

```text
core/services/credit_service.py
core/services/credit_ledger_service.py
core/services/group_red_packet_service.py
core/services/market_service.py
core/services/source_credit_service.py
core/services/cross_node_transfer_service.py
core/services/transfer_service.py
core/api_routes/credit_routes.py
```

### Hive / ledger

```text
core/hive/
core/ledger/
core/credit_protocol.py
core/api_routes/hive_routes.py
core/api_routes/hive_task_routes.py
core/api_routes/transfer_routes.py
```

### Operations

```text
deploy/sases-credit-reconcile.*
deploy/sases-cross-transfer-expire.*
deploy/sases-hive-*.service
deploy/sases-hive-*.timer
scripts/run_hive_eval.py
scripts/check_failover_ready.py
scripts/check_node_versions.py
```

### Tests

```text
tests/test_hive_*.py
tests/test_credit_*.py
tests/test_*ledger*.py
tests/test_cross_transfer*.py
tests/test_market_ledger.py
```

## Current staging

This tree still contains several private files above. The guard returns 404 for
`/hive`, `/transfer`, `/anchor`, `/settlement`, `/credits`, `/market`, but the
code is still present.

Do not change the repository to public until the manifest has no private files.

## Removal order

1. Move ledger and Hive to `sases-cloud`.
2. Move transfer/anchor/settlement service and routes.
3. Move red-packet/market credit services.
4. Remove deploy timers/scripts.
5. Add import-graph CI check.
6. Re-run community tests and E2E.
