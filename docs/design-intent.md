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
- Not an agent tool provider. Hermes's plugin stays where it is.
- Not a model browser or a launcher for arbitrary software.

## Why it exists

The stack already has owners for every job except visibility:

| Job | Owner | Settled |
|---|---|---|
| Load / unload / VRAM accounting / routing | llama-swap | yes |
| Spawn and stop ComfyUI, gate its VRAM | llama-swap (`/comfyui` + `cmd`/`cmdStop`) | yes, needs v279 |
| TTS / ASR | audio.cpp, launched by swap | yes |
| Graph translation, audiobook assembly, voice library | Hermes plugin (`toolbox`) | yes, untouched |
| **See it all, start and stop it, in one place** | **nobody** | **this project** |

That last row is the entire reason perch exists. Everything above it is somebody else's
job, already solved or being solved elsewhere, and perch must not re-own any of it.

## The three concerns, kept apart

This is the correction that produced this project. The old attempt failed by welding three
different things into one application, so each change forced a change in the others.

**1. Endpoints — other people's.** llama-swap and ComfyUI already expose complete HTTP APIs.
perch *consumes* them. It does not wrap, abstract, or re-export them. If llama-swap can do
something, perch calls llama-swap; it does not build a second way to do it.

**2. Tools — the agent's.** What the Hermes agent can call. Lives in the Hermes plugin.
Deliberately **not** part of perch, and not rebuilt here. If an agent needs to start
ComfyUI, that tool belongs to the plugin, and the plugin talks to llama-swap directly like
any other client.

**3. The panel — perch's.** Human-facing visibility and control of the same underlying
state. It reads the same endpoints the tools read. It has no privileged path, no separate
source of truth, no private API for the tools to use.

The rule that keeps them apart: **perch never becomes the only way to do something.** If
stopping a model is possible only through perch's UI, perch has failed. Every action in the
panel must be an action already available to any HTTP client.

## What it must never do

- Never own a model's lifecycle logic that llama-swap already implements (eviction, TTL,
  routing, concurrency). If perch makes an eviction decision, that decision belongs in
  swap's config instead.
- Never hold GPU state in memory as the truth. Read it live. A cached "what's loaded" is
  wrong the moment the agent acts.
- Never require being started at boot. It is opened when wanted.
- Never take a dependency on the Hermes plugin, and never be required by it.

## Success, concretely

- The icon tells you whether the card has room before you ask for something heavy.
- A model left loaded by mistake is visible and one click from gone.
- ComfyUI can be started for workflow authoring without evicting a resident LLM.
- You never open a terminal to find out what is loaded.
- Closing perch changes nothing about what is running.

## Open — for research, not assumed

- Which llama-swap endpoints are useful vs noise for a panel (every one must be enumerated
  and tested, not read off a doc).
- Which ComfyUI endpoints are useful, and where the boundary sits between "show me" and
  "operate on it".
- The UI stack, and whether a top-bar icon is even reachable on this desktop.
- Whether the panel should show anything at all about audio.cpp models, which swap launches
  but cannot introspect.

See `research/` for what has been verified, and `specs/` for what has been decided.
