# Task 3 — LLM entries: D12 collapse, CUDA env, thinking filters

**Source:** `PHASES/PH-0/phase-0.md` → Task 3
**Related specs:** `specs/phase-0-stack.md`, `specs/directives.md`,
`Toolbox_API/docs/stack-redesign.md` → **D12** (the decision this task implements)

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

## What D12 actually says (do not re-derive it)

**Two states, not three.** `preset_profile` (`general` | `coding` | `reasoning`) collapses to
"is thinking on". `coding` was **unreachable** — `preset_profile` is only ever sent as
`general` or `reasoning` (`llm.py:155,166,178,206,216`; `vision.py:117`).

| | temperature | top_p | presence_penalty |
|---|---|---|---|
| thinking on | 1.0 | 0.95 | 1.5 |
| thinking off | 0.7 | 0.8 | 1.5 |

**Why filters, not a proxy.** llama.cpp itself only does two states:
`reasoning_effort` is honoured **only** for the literal `"none"`
(`server-common.cpp:1090`). Graded effort was never reaching it. So the old
effort→budget translation produced a distinction the server discarded.

**Verified, so don't re-test:** swap `filters` has `stripParams` (comma-separated keys
removed), `setParams` (force-set; **a key ending in `?` is set only when the request does not
carry it**), and `setParamsByID` (runs after `setParams`, wins; auto-creates an alias).
`setParams` sets fixed values and **cannot transform** — so no effort→budget mapping can live
in swap. That is a hard ceiling, not a preference.

**Hermes already sends the switch** (`plugins/model-providers/custom/__init__.py:51`,
`build_api_kwargs_extras`): `reasoning_effort: "none"` when reasoning is off, a graded level
otherwise, omitted when unset. No alias, no translation needed.

## Checklist

### 3a — CUDA env on all four LLM entries

Add the same `LD_LIBRARY_PATH` block the audio entries use (see `pocket_tts` in
`config.yaml`) to `embedding`, `qwen-27B-Q2`, `qwen-27B-IQ4`, `glm46v-vision`.

**Check:** with a clean environment, `embedding` starts and answers an embeddings request.
`qwen-27B-Q2` starts and answers a chat completion. (Both failed without this; the audio
entries are the working precedent.)

### 3b — `--reasoning-format deepseek` in the LLM commands

D12: this is a **server flag**, not a per-request field, so it belongs in each model's `cmd`.
Applies to the chat models (`qwen-27B-Q2`, `qwen-27B-IQ4`, `glm46v-vision`); `embedding`
serves no chat and does not need it.

**Check:** a chat response returns thoughts in `reasoning_content`, and `content` carries no
` thinking` tags.

### 3c — Sampler defaults per model as `filters`

**Qwen (two states, from D12):**

| | temperature | top_p | presence_penalty |
|---|---|---|---|
| thinking on | 1.0 | 0.95 | 1.5 |
| thinking off | 0.7 | 0.8 | 1.5 |

Constants only, **with `?`** so an explicit request value wins:

```yaml
filters:
  setParams:
    temperature?: 1.0
    top_p?: 0.95
    presence_penalty?: 1.5
```

The table has two rows and a static default is only one of them, so pick the **thinking-on**
row and record in the entry's comment that a non-thinking request is not getting its own
sampler defaults — llama.cpp cannot switch them per request, because `setParams` cannot
transform. This is D12's accepted ceiling, not an oversight.

**GLM-4.6V publishes one sampling profile, not two** — the same parameters in both thinking
states, which is not the same as "cannot switch thinking":

```yaml
filters:
  setParams:
    top_p?: 0.6
    top_k?: 2
    temperature?: 0.8
    repetition_penalty?: 1.1
```

`max_generate_tokens: 16K` is a cap, not a sampler default — do not put it in `filters`; it
belongs wherever the request or the context window already constrains output length.

So the two models differ only in whether the sampling row changes with thinking. Both still
switch (3d).

**Check:** a request that omits sampling params gets the configured values; a request that
sets `temperature` keeps its own value.

### 3d — `chat_template_kwargs?` for the thinking switch

```yaml
setParams:
  chat_template_kwargs?: { enable_thinking: true }
```

**`?` is load-bearing.** Without it the key is force-replaced wholesale and clobbers a
request that carries its own `chat_template_kwargs` — exactly the failure the old config's
header comment warned about. With it, Hermes's `reasoning_effort: "none"` turns thinking off
before the template runs, so this default never conflicts.

**Applies to both models.** GLM's docs give one sampling profile for both states — they do not
say it cannot switch. Its existing entry already carries `thinking_body_param: true` and
`--jinja` for exactly that reason, so the switch is live there too.

**Check:** Qwen and GLM — request with `reasoning_effort: "none"` → no reasoning content;
request without it → thinking on, matching the template default.

### 3e — `stripParams: "reasoning_effort"`

llama.cpp ignores every effort level except `none`, so the field is misleading in a request
log once it has done its one job.

**Check:** swap's request log / the child's received body shows no `reasoning_effort` after
the filter runs.

### 3f — Delete the stale header comment

The config's opening block states *"The Toolbox is the single source of truth for thinking"*
and explains why no thinking filters exist. D12 inverts this. Two parts:

- The **warning inside it is still true**: a whitelisted parent key is replaced wholesale, so
  a nested object set by a filter clobbers the request's own. That is why 3d uses `?`.
- The **conclusion is now wrong** and would misdirect whoever edits this next.

Rewrite it to describe what the config now does.

**Check:** the header describes filters as the mechanism and names no proxy as the source of
truth.

## Open — verify, do not assume

- **Do the LLM entries need a `capabilities` block** the way the audio ones have? Only if
  something queries it. Test before adding.
- **Does `stripParams: "reasoning_effort"` hurt GLM?** GLM's template reads the thinking
  switch; confirm the switch actually arrives via `chat_template_kwargs.enable_thinking` and
  is not relying on `reasoning_effort` surviving to the body. Verify on a GLM request before
  applying 3e to it.
- **Does Hermes's vision path honour the same two-state behaviour for Qwen**, or does vision
  route only to GLM? Confirm which model a vision request actually lands on.
- **Qwen's non-thinking sampler row is unreachable** with static filters (see 3c). Confirm
  that is acceptable in practice — if not, it is a client-side concern, not a swap one.

## Revert

Each step is an additive block on an existing model entry: remove the `env:`, `filters:` and
the `--reasoning-format` flag, and restore the header comment. No model definition changes.

## Notes for Task 4

D12 assumes **no proxy between Hermes and swap**. Task 4 deletes the `Toolbox` provider, so
these filters are the whole thinking policy. If Task 4 is reverted, the old policy layer would
double-apply on top of these filters — the two are not designed to coexist.
