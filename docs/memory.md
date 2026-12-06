# Memory

SASES stores small user memories in SQLite and retrieves them with a hybrid
FTS + embedding recall.

## Scopes

```text
global   available across sessions
session  scoped to one conversation
```

## API

```text
GET    /memory?scope=global
GET    /memory?scope=session&session_id=123
POST   /memory
DELETE /memory/{id}
```

Write:

```json
{
  "key": "preferred_language",
  "value": "zh",
  "scope": "global"
}
```

## Rules

- Per-user isolation.
- Upsert by `(user_id, scope, session_id, key)`.
- `session` requires `session_id`.
- Global and current-session memories are injected into the agent prompt as a
  bounded `## Saved memory` block (max 30 entries / 2000 chars).
- Do not store passwords, tokens, or private keys.

## Recall

`safety_memory` stores longer-lived operational memories.

```text
schema v22: embedding BLOB, embedding_model, embedding_at
write path: remember() stores text first, then tries an embedding
recall:     FTS candidates + cosine over the latest 1000 rows per user
score:      0.7 * vector + 0.3 * FTS
fallback:   FTS-only when no local/API embedder is available
```

Backfill:

```bash
python scripts/backfill_memory_embeddings.py --user-id 3 --limit 200
python scripts/backfill_memory_embeddings.py --user-id 3 --limit 200 --apply
```

Dry-run is the default.
