## Perch Engineering Directives

### 1. Architectural Boundaries (Non-Negotiable)
- **Endpoints vs. Panel, strictly separated:** Keep upstream API clients (HTTP, SSE/WS, payload parsing) completely isolated from UI state and rendering. A change in an upstream JSON shape must never touch UI code; a UI layout change must never touch network code.
- **Zero owned truth:** Never maintain shadow state of "what is loaded", model lifecycles, or VRAM ownership in memory as a source of truth. Always read live from upstream endpoints/streams and render the latest snapshot (or explicit stale/disconnected state).
- **No logic leakage:** Never implement eviction, TTLs, queues, retries-as-orchestration, or process spawning in perch. Every panel action must map 1:1 to a public upstream endpoint (or standard OS inspection if specified). If an action isn't possible via an existing upstream API, do not invent it in perch.
- **No welding:** Do not create shared mega-structs, global app state blobs, or cross-service abstractions that couple `llama-swap`, `ComfyUI`, and UI components together. Each upstream integration stays independent and replaceable.
- **Fail open, never block:** Offline, slow, or partial upstream services must degrade gracefully in the UI without freezing the panel or crashing the process.

### 2. Code Practices
- **Concrete over clever:** Do not build generic "provider frameworks", plugin registries, or wrapper abstractions over HTTP APIs. Write small, direct, explicit adapters for each actual service (`llama-swap`, `ComfyUI`).
- **Parse at the boundary:** Validate and convert raw upstream JSON into minimal, strictly typed internal view/domain structs right at the client boundary. Discard unused upstream fields immediately.
- **Pure presentation:** UI components/views take read-only state and emit user intents. They must never perform HTTP requests, build URLs, parse raw JSON, or inspect service internals.
- **Explicit error states:** Never silently swallow network, timeout, or parse errors, and never treat "request failed" as "nothing is running". Distinguish clearly between `idle/empty` and `unreachable/error`.
- **No speculative features:** Only build what is decided — `docs/design-intent.md` and `docs/app.md` are the decided record. Do not add config flags, caching layers, fallbacks, or "for later" hooks unless explicitly asked.
- **Small, cohesive files:** Prefer small, single-responsibility modules with shallow call stacks. If a function mixes I/O, data transformation, and UI formatting, split it.

### 3. Comment Hygiene
- **Why, never what:** Do not narrate obvious code (`// fetch running models`). Use comments only for non-obvious invariants, edge cases, and *why* a decision was made.
- **Mark verified vs. assumed:** Upstream APIs change and have quirks. Document observed behavior (`// Verified llama-swap v279: /running omits unloaded models`), and explicitly flag anything not yet verified against a live instance (`// ASSUMPTION: ...` or `// TODO(verify): ...`).
- **No noise or dead code:** Never leave commented-out code, decorative section banners (`// === HELPERS ===`), changelog remarks (`// updated from X`), or conversational filler.
- **Boundary-only docs:** Document module entry points and external data contracts concisely. Skip boilerplate docstrings on self-explanatory helpers and UI components.

### 4. Agent Workflow Rules
- **Do not guess upstream APIs:** Never invent or assume `llama-swap` or `ComfyUI` endpoint paths, query params, status codes, or response fields from memory. Check the live-verified references (`docs/llama-swap-api.md`, `docs/comfyui-api.md`) first; if undocumented, flag it as needing live verification rather than guessing.
- **Minimum viable diff:** Make the smallest clean change that solves the current task. Do not refactor unrelated code unless asked.