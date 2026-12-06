# Community schema plan

## Goal

`SASES_EDITION=community` must start and pass tests without credits tables or
credits routes. Cloud keeps the existing schema.

## Keep in community

- users (without credits usage in UI/API)
- conversations
- messages
- groups
- group_members
- group_messages
- pets / game_resources (optional)
- model_configs
- prompt_versions / eval tables
- agent_runtime / supervisor_runs
- agent_artifacts / agent_feedback

## Remove from community

- credit_accounts
- credit_ledger
- credit_pool
- cdk / redeem codes
- group_credits projection
- group_stakes
- group_red_packets
- group_red_packet_claims
- market orders tied to credits
- credit transfer events

## Migration order

1. Add `SASES_EDITION` guard to table creation.
2. Create `community` DB from migrated parent without credit tables.
3. Add a startup check: community must not query credit tables.
4. Add contract tests with a fresh community DB.
5. Keep cloud migration path unchanged.
6. Do not run this migration against production cloud DB.

## Foreign keys

Before dropping a table, find every FK reference:

```sql
PRAGMA foreign_key_list(<table>);
```

Use a migration checklist per table. Do not drop a parent table while child
rows still reference it.

## API

Community:

```text
/credits             404
/cdk                 404
/group/*/pool        404
/group/*/red-packet  404
/market              404
```

Cloud keeps all existing routes.

## UI

Community hides:

- me -> wallet
- group settings -> group credits
- red packet cards
- market entry

Already implemented in `static/modules/edition.js`, `me.js`,
`group_chat.js`, `sidebar.js`, `market.js`.

## Tests

```text
[ ] fresh community DB has no credit tables
[ ] app starts with community DB
[ ] login works
[ ] messages work
[ ] groups work without credits
[ ] /credits 404
[ ] cloud DB still passes full suite
```
