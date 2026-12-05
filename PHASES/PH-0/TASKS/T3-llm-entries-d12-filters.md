# Task 3 — LLM entries: D12 collapse, CUDA env, thinking filters

**Source:** `PHASES/PH-0/phase-0.md` → Task 3
**Related specs:** `specs/phase-0-stack.md`, `specs/directives.md`,
`Toolbox_API/docs/stack-redesign.md` → **D12** (the decision this implements)

## Objective

Bring the four pre-existing LLM entries up to the same standard the audio entries already
meet, and implement D12: thinking/non-thinking only, expressed as llama-swap `filters` rather
than a proxy policy layer.

Three concrete gaps, all verified in the current `config.yaml`:

| Gap | Evidence |
|---|---|
| No CUDA env on any LLM entry | `embedding`, `qwen-27B-Q2`, `qwen-27B-IQ4`, `glm46v-vision` have no `env:` block; Task 2 established `llama-server` fails in a clean environment |
| No `--reasoning-format` on any LLM `cmd` | D12 requires it in the model's command, not a filter |
| No `filters` at all | D12's sampler defaults and `enable_thinking` constants live here |

## Ground rules

- Facts about swap `filters` come from **v279 docs**, never the stale v197 checkout (see
  Task 1's note).
- D12 is a **deletion** as much as an addition. What it removes lives in the Toolbox API and
  disappears in Task 5 — do not port any of it here. See "What D12 removes" in
  `specs/phase-0-stack.md`.
- Additive config only. No model definition, cmd path or quant changes.

## Decisions

- **GLM-4.6V publishes one sampling profile, not two.** Its published recommendation is a
  single set (`top_p 0.6`, `top_k 2`, `temperature 0.8`, `repetition_penalty 1.1`) with no
  thinking/non-thinking variant. Per the user: that means *the settings are the same*, not
  that it cannot switch thinking. So GLM gets one row **and** the switch.
- **Qwen keeps two rows, but only one can be a static default.** `setParams` cannot transform,
  so the non-thinking row is unreachable through filters. Accepted ceiling, recorded in the
  entry comment rather than worked around.
- **`?` on every key.** A whitelisted parent key is replaced wholesale, so `setParams` without
  `?` would clobber a request that carries its own value. This is the failure the old config
  header warned about, and it becomes load-bearing now that filters are the policy.

## What D12 says (do not re-derive)

**Two states, not three.** `preset_profile` (`general` | `coding` | `reasoning`) collapses to
"is thinking on". `coding` was **unreachable** — `preset_profile` is only ever sent as
`general` or `reasoning` (`llm.py:155,166,178,206,216`; `vision.py:117`).

**Why filters, not a proxy.** llama.cpp itself only does two states: `reasoning_effort` is
honoured **only** for the literal `"none"` (`server-common.cpp:1090`). Graded effort never
reached it, so the old effort→budget translation produced a distinction the server discarded.

**Verified, so don't re-test:** `stripParams` (comma-separated keys removed), `setParams`
(force-set; a key ending in `?` is set only when the request does not carry it),
`setParamsByID` (runs after `setParams`, wins, auto-creates an alias). `setParams` sets fixed
values and **cannot transform** — no effort→budget mapping can live in swap.

**Hermes already sends the switch** (`plugins/model-providers/custom/__init__.py:51`,
`build_api_kwargs_extras`): `reasoning_effort: "none"` when reasoning is off, a graded level
otherwise, omitted when unset. No alias, no translation needed.

## Checklist

### 3a — CUDA env on all four LLM entries

- [ ] The same `LD_LIBRARY_PATH` block the audio entries use (see `pocket_tts` in
      `config.yaml`) added to `embedding`, `qwen-27B-Q2`, `qwen-27B-IQ4`, `glm46v-vision`
- [ ] Check: in a clean environment `embedding` answers an embeddings request
- [ ] Check: in a clean environment `qwen-27B-Q2` answers a chat completion
      (both failed without this; the audio entries are the working precedent)

### 3b — `--reasoning-format deepseek` in the chat commands

D12: this is a **server flag**, not a per-request field, so it belongs in each model's `cmd`.
Applies to `qwen-27B-Q2`, `qwen-27B-IQ4`, `glm46v-vision`; `embedding` serves no chat.

- [ ] Flag added to the three chat models' `cmd`
- [ ] Check: thoughts arrive in `reasoning_content`, `content` carries no `think` tags

### 3c — Sampler defaults as `filters`

**Qwen** — two rows, static default is the thinking-on one:

| | temperature | top_p | presence_penalty |
|---|---|---|---|
| thinking on | 1.0 | 0.95 | 1.5 |
| thinking off | 0.7 | 0.8 | 1.5 |

```yaml
filters:
  setParams:
    temperature?: 1.0
    top_p?: 0.95
    presence_penalty?: 1.5
```

**GLM** — its single published row:

```yaml
filters:
  setParams:
    top_p?: 0.6
    top_k?: 2
    temperature?: 0.8
    repetition_penalty?: 1.1
```

`max_generate_tokens: 16K` is a cap, not a sampler default — it does not belong in `filters`.

- [ ] Qwen entries carry the thinking-on row, with a comment recording that the non-thinking
      row is unreachable
- [ ] GLM entry carries its single row
- [ ] Check: a request omitting sampling params gets the configured values
- [ ] Check: a request setting `temperature` keeps its own value

### 3d — `chat_template_kwargs?` for the thinking switch

```yaml
setParams:
  chat_template_kwargs?: { enable_thinking: true }
```

- [ ] Added to both Qwen entries and `glm46v-vision`
- [ ] Check (Qwen): `reasoning_effort: "none"` → no reasoning content; without it → thinking on
- [ ] Check (GLM): same two behaviour states

GLM's existing entry already carries `--jinja` and `thinking_body_param: true` for this.

### 3e — `stripParams: "reasoning_effort"`

llama.cpp ignores every effort level except `none`, so the field is misleading in a request
log once it has done its one job.

- [ ] Applied to the Qwen entries
- [ ] Check: the child's received body shows no `reasoning_effort`
- [ ] GLM deferred pending the open question below

### 3f — Rewrite the stale header comment

The config's opening block states *"The Toolbox is the single source of truth for thinking"*
and explains why no thinking filters exist. D12 inverts this.

Two parts of that comment:

- **Still true:** a whitelisted parent key is replaced wholesale, so a nested object set by a
  filter clobbers the request's own. That is why 3d uses `?`.
- **Now wrong:** the conclusion, which would misdirect whoever edits this next.

- [ ] Header rewritten to describe filters as the mechanism, naming no proxy as source of truth
- [ ] `PHASES/PH-0/phase-0-notes.md` updated
- [ ] Final Brief written below
- [ ] Committed

## Open — verify, do not assume

- **Does 3e break GLM?** Its template reads the thinking switch; confirm the switch arrives via
  `chat_template_kwargs.enable_thinking` and does not rely on `reasoning_effort` surviving into
  the body. Apply 3e to GLM only after that is settled.
- **Do the LLM entries need a `capabilities` block** the way the audio ones have? Only if
  something queries it.
- **Which model does a vision request land on?** Qwen-27B has `vision: false` in its metadata,
  so vision should route to `glm46v-vision`. Confirm, because 3c/3d behave per-model.
- **Is Qwen's unreachable non-thinking row acceptable in practice?** If not it is a
  client-side concern — there is no swap-side route.

## Revert

Each step is an additive block on an existing entry: remove the `env:`, `filters:` and the
`--reasoning-format` flag, restore the header comment. No model definition changes.

## Notes for Task 5

D12 assumes **no proxy between Hermes and swap**. Task 5 deletes the `Toolbox` provider, so
these filters become the whole thinking policy. If Task 5 is reverted, the old policy layer
would double-apply on top of these filters — the two are not designed to coexist.

## Final Brief

_To be written on completion._
