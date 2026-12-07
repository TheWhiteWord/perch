# Hermes effort selector can produce 400s on Qwen — narrow or accept?

**Category:** inference · **Status:** client-side decision pending (Hermes-side,
not perch's)

## The issue

- llama.cpp b13019 makes graded `reasoning_effort` template-driven. Verified
  live: Qwen3.8-27B honors `low`/`medium`/`xhigh`; `minimal`/`max` → **HTTP 400**
  ("not supported by the chat template"). GLM-4.6V-Flash is unaffected
  (on/off only — its template has no `reasoning_effort` at all).
- Hermes's custom profile declares the full OpenAI-compat ladder
  (`none,minimal,low,medium,high,xhigh,max`), so its effort selector can emit
  values the Qwen models reject.

## Options

- **Narrow the declared effort set** in the Hermes provider config (client-side;
  no swap-side route exists or is needed). The UI selector then only offers
  valid levels.
- **Accept the 400s** — the error is precise and typed; the user retries with a
  supported level.

## Why it matters

UX-only. Nothing in perch or swap breaks: the wire format itself is safe
(`none` when off, clamped graded level otherwise). Decide by whether a 400 on
`minimal`/`max` annoys in practice.
