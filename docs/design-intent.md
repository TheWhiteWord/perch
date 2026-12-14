# perch

A desktop control panel for local AI inference.

It answers one question without opening anything: **what is running on this machine right
now, what is it using, and can I change that from here?**

A top-bar icon. Click it, see every model and process that can occupy the GPU, see how much
of the card each is holding, start and stop them. No terminal, no web interfaces in three
different tabs, no remembering which service has to be up before which.

## What it is not

- Not an inference server. It does not proxy requests, does not own an API surface for
  models, does not translate protocols.
- Not a workflow engine. It does not build, translate, or execute ComfyUI graphs.
- Not a model browser or a launcher for arbitrary software.

## Why it exists

The stack already has owners for every job except visibility:

| Job | Owner | Settled |
|---|---|---|
| Load / unload / VRAM accounting / routing | llama-swap | yes |
| ComfyUI lifecycle | whoever needs it: agent session (comfy-mcp trio), user launcher, or perch (subprocess to the same comfy-cli) | yes |
| TTS / ASR | audio.cpp, launched by swap | yes |
| **See it all, start and stop it, in one place** | **nobody** | **this project** |

That last row is the entire reason perch exists. Everything above it is somebody else's
job, already solved or being solved elsewhere, and perch must not re-own any of it.

## The two concerns, kept apart

This is the correction that produced this project. The old attempt failed by welding
several different things into one application, so each change forced a change in the others.

**1. Endpoints — other people's.** llama-swap and ComfyUI already expose complete HTTP APIs.
perch *consumes* them. It does not wrap, abstract, or re-export them. If llama-swap can do
something, perch calls llama-swap; it does not build a second way to do it.

**2. The panel — perch's.** Human-facing visibility and control of that same underlying
state. It has no privileged path and no separate source of truth.

The rule that keeps them apart: **perch never becomes the only way to do something.** If
stopping a model is possible only through perch's UI, perch has failed. Every action in the
panel must be an action already available to any HTTP client.

## What it must never do

- Never own a model's lifecycle logic that llama-swap already implements (eviction, TTL,
  routing, concurrency).
- Never hold GPU state in memory as the truth. Read it live. A cached "what's loaded" is
  wrong the moment anything else acts.
- Never require being started at boot. It is opened when wanted. *(Amended
  2026-12-07: perch itself starts with the session — as an observer only. Its
  startup opens two sockets at most and renders whatever it finds, including
  "down". The servers are never started by perch; see `docs/stack-and-deps.md`
  → Distribution.)*
- Never become a dependency of anything else on this machine.

## Success, concretely

- The icon tells you whether the card has room before you ask for something heavy.
- A model left loaded by mistake is visible and one click from gone.
- ComfyUI is visible in the panel whenever it is running.
- You never open a terminal to find out what is loaded.
- Closing perch changes nothing about what is running.

## Where the answers live

The research questions this project opened with are settled — every endpoint
enumerated and called live, the stack chosen and costed, the desktop surface
verified. The answers are documented, not assumed:

- **What the panel can show and do** — `docs/app.md` (the contract: what each
  field feeds, and the honest limits), with the capability evidence in the
  live-verified API references.
- **The evidence** — `docs/llama-swap-api.md`, `docs/comfyui-api.md` (live
  transcripts), `docs/stack-and-deps.md` (stack decision + cost).
- **The environment** — `docs/inference-plane.md` (what the machine runs and
  how it is wired).
- **Still unresolved** — `docs/open/` (one file per open item, by category).
- **Engineering rules** — `docs/directives.md`.
