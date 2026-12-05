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

- [x] The same `LD_LIBRARY_PATH` block the audio entries use (see `pocket_tts` in
      `config.yaml`) added to `embedding`, `qwen-27B-Q2`, `qwen-27B-IQ4`, `glm46v-vision`
- [x] Check: in a clean environment `embedding` answers an embeddings request
      (verified: swap started under `env -i`, 768-dim vector returned)
- [x] Check: in a clean environment `qwen-27B-Q2` answers a chat completion
      (verified in the same session; artifacts in `tests/inference/llms/`)

### 3b — Sampler defaults as `filters`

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

- [x] Qwen entries carry the thinking-on row, with a comment recording that the non-thinking
      row is unreachable
- [x] GLM entry carries its single row
- [x] Check: a request omitting sampling params gets the configured values
      (echo-upstream probe: `t3-filter-forwarded-bodies.jsonl`, body A)
- [x] Check: a request setting `temperature` keeps its own value
      (same probe, body B — all own values pass through untouched)

### 3c — `chat_template_kwargs?` for the thinking switch — **deviated: kwarg dropped (user decision)**

```yaml
setParams:
  chat_template_kwargs?: { enable_thinking: true }
```

**Outcome: not applied to any entry.** Live isolation on the installed build showed the
injected `chat_template_kwargs.enable_thinking: true` **overrides** `reasoning_effort:
"none"` in the same request, on both Qwen and GLM (direct llama-server test: `none` alone →
thinking off; `none` + injected kwarg → thinking on). Hermes cannot send
`chat_template_kwargs`, so the filter would have made thinking impossible to turn off
through swap. Both models' native template default is already thinking-on (verified), so the
filter was redundant even where it was not harmful. Request-side `chat_template_kwargs`
still passes through untouched when a client sends it.

- [x] ~~Added to both Qwen entries and `glm46v-vision`~~ — dropped, see above
- [x] Check (Qwen): `reasoning_effort: "none"` → no reasoning content; without it → thinking on
      (end-to-end through swap, post-fix: `t3-qwen-q2-effort-none.json` / `t3-qwen-q2-thinking-default.json`)
- [x] Check (GLM): same two behaviour states
      (`t3-glm-effort-none.json` / `t3-glm-default.json`)

GLM's existing entry already carries `--jinja` and `thinking_body_param: true` for this.

### 3e — `stripParams: "reasoning_effort"` — **dropped (user decision)**

llama.cpp ignores every effort level except `none`, so the field is misleading in a request
log once it has done its one job.

**Outcome: not applied to any entry.** `reasoning_effort: "none"` is read by llama.cpp from
the request body (`server-common.cpp:1089-1094`) and is the only thinking-off signal an
OpenAI client can send; swap rewrites the body *before* forwarding (v279 README), so
stripping the field would kill the off-switch for every model. The cosmetic log-noise cost
of keeping it is accepted.

- [x] ~~Applied to the Qwen entries~~ — dropped, see above
- [x] ~~Check: the child's received body shows no `reasoning_effort`~~ — n/a; the echo probe
      confirmed swap forwards the field untouched
- [x] ~~GLM deferred pending the open question below~~ — resolved: 3e would break GLM
      identically (verified: GLM turns thinking off on `none` only while the field survives)

### 3f — Rewrite the stale header comment

The config's opening block states *"The Toolbox is the single source of truth for thinking"*
and explains why no thinking filters exist. D12 inverts this.

Two parts of that comment:

- **Still true:** a whitelisted parent key is replaced wholesale, so a nested object set by a
  filter clobbers the request's own. That is why 3d uses `?`.
- **Now wrong:** the conclusion, which would misdirect whoever edits this next.

- [x] Header rewritten or removed entirely. Describe only what is strictly necessary if necessary, naming no proxy as source of truth
      (new header documents the `?` semantics, the native-default-on / `none`-off design,
      and forbids re-adding a kwarg injection or a `reasoning_effort` strip)
- [x] `PHASES/PH-0/phase-0-notes.md` updated
- [x] Final Brief written below
- [x] Committed

## Open — verify, do not assume (all resolved)

- **Does 3e break GLM?** — Yes, identically to Qwen: `reasoning_effort: "none"` must
  survive into the body; GLM's off-switch does not depend on `chat_template_kwargs`
  reaching it. 3e dropped entirely (user decision).
- **Do the LLM entries need a `capabilities` block?** — No: nothing in phase 0 queries it
  (unlike `/v1/audio/voices`, which is answered from config for audio). Not added.
- **Which model does a vision request land on?** — Swap routes purely by the request's
  `model` value; `metadata.vision` is informational. Vision lands on `glm46v-vision` iff
  the client names it — a Task 5 (Hermes wiring) concern, nothing swap-side.
- **Is Qwen's unreachable non-thinking row acceptable in practice?** — Accepted ceiling,
  recorded in the entry comment. If it ever matters, the fix is client-side (send explicit
  sampling params with the off request); there is no swap-side route.

## Revert

Each step is an additive block on an existing entry: remove the `env:`, `filters:` and the
`--reasoning-format` flag, restore the header comment. No model definition changes.

## Notes for Task 5

D12 assumes **no proxy between Hermes and swap**. Task 5 deletes the `Toolbox` provider, so
these filters become the whole thinking policy. If Task 5 is reverted, the old policy layer
would double-apply on top of these filters — the two are not designed to coexist.

The thinking policy that reaches Task 5, verified live: **no body field → thinking on
(native template default); `reasoning_effort: "none"` → thinking off.** Hermes's existing
wire format already produces exactly this — no alias, no translation needed. Two hard
constraints for whoever edits the config next: never inject
`chat_template_kwargs.enable_thinking` via filters (it overrides the `"none"` switch), and
never strip `reasoning_effort`.

## Final Brief

All additive changes are live in `/mnt/AI/AI_Runtimes/llama-swap/config.yaml` and verified
against the running v279 binary and the installed llama.cpp build. Artifacts in
`tests/inference/llms/`.

- **3a done.** The audio entries' `LD_LIBRARY_PATH` env block is on all four LLM entries.
  Verified with swap started under `env -i` (no CUDA libs anywhere in the parent
  environment): `embedding` answers `/v1/embeddings` (768-dim vector),
  `qwen-27B-Q2` answers a chat completion.
- **`--reasoning-format deepseek` added** to the three chat cmds (`embedding` is not a chat
  model). Verified on both families: thinking arrives in `message.reasoning_content`,
  `content` carries no `think` tags.
- **3b done.** Qwen entries carry the thinking-on row (temperature 1.0, top_p 0.95,
  presence_penalty 1.5) with the unreachable-row comment; GLM carries its single published
  row (top_p 0.6, top_k 2, temperature 0.8, repetition_penalty 1.1). Verified with a
  scratch echo upstream on a second swap instance
  (`t3-filter-forwarded-bodies.jsonl`): omitted params are injected, request-supplied
  values pass through untouched.
- **3c deviated — kwarg dropped (user decision).** Live isolation proved the injected
  `chat_template_kwargs?: { enable_thinking: true }` overrides `reasoning_effort: "none"`
  on both Qwen and GLM — it is an override, not a default, and it would have been the one
  way to break D12's two-state design, since Hermes cannot send `chat_template_kwargs`.
  Both models' native default is thinking-on, so nothing is lost. The two states are now:
  no body field → thinking on; `reasoning_effort: "none"` → thinking off. Verified
  end-to-end through swap for both models, in both states.
- **3e dropped (user decision).** `reasoning_effort` must survive to llama.cpp — it is the
  off-switch. The field stays in the body; graded values remain ignored by llama.cpp
  (verified earlier: only the literal `"none"` is honoured).
- **3f done.** Header rewritten: documents the `?` set-if-undefined semantics, the
  native-default-on / `"none"`-off design, and forbids re-adding a kwarg injection or a
  `reasoning_effort` strip. No proxy named as source of truth.
- **Open questions resolved** (see the Open section): no `capabilities` block (nothing
  queries it); vision routing is client-driven — a Task 5 wiring concern; Qwen's
  unreachable non-thinking sampling row stands as the accepted ceiling.

Machine state: swap and all upstreams stopped after testing; GPU back at its ~690 MiB
baseline. Revert = remove the added `env:`, `filters:` blocks and `--reasoning-format`
flags, restore the old header (its conclusion line is quoted in the 3f description above).
