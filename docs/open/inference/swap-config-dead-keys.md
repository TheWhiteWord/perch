# Production swap config carries dead listen keys

**Category:** inference · **Status:** flagged, owner's call

## Question

Keep or clean the dead `server:` block (and any top-level `listen:`) in
`/mnt/AI/AI_Runtimes/llama-swap/config.yaml`?

## Verified facts

- v279 has **no `server.listen` key** — listen is a `-listen` flag only
  (verified: top-level schema via `/api/mcp`, plus a scratch config where both
  `server.listen` and a top-level `listen:` were ignored and the default `:8080`
  was bound).
- Today it is harmless: the config's values coincide with the default. But any
  future port change made via config would **silently not happen**.
- Transcripts: `docs/llama-swap-api.md` §Critical findings, finding 1.

## How to settle

Either delete the dead block from the config (one edit, restart swap), or leave
it and record that port changes go through the `-listen` flag. Machine-owner
decision; nothing in perch depends on it either way.
