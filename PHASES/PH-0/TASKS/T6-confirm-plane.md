# T6 — Confirm the whole plane from one place

**Objective:** with only llama-swap running, prove `/running`, `/api/performance` and
`/v1/models` account for every inference server on the machine (LLM, TTS, ASR), and
that killing swap kills all inference while ComfyUI (a systemd unit, not a swap model)
is untouched. This is the gate for phase 1.

## Checks (from phase-0.md)

- [x] `/running`, `/v1/models`, `/api/performance` describe all 7 swap models
      (embedding, glm46v-vision, pocket_tts, qwen-27B-IQ4, qwen-27B-Q2, qwen3_asr,
      qwen3_tts) — and nothing else
- [x] ComfyUI never appears in swap's `/running` (no `comfy`/`8188` anywhere in swap
      config; `pgrep comfy` shows only the idle comfy-mcp wrapper; not running at
      check time — its unit is standalone, verified no swap references)
- [x] `/api/performance` returns per-device series (devices: system, cpu:0..15,
      net:enp7s0, pci:0000:08:00.0 — GPU; series carry per-metric timestamps)
- [x] Kill swap → LLM chat fails (APIConnectionError, connection refused), TTS fails
      (Connection refused), ASR fails (Connection refused) — all inference dead
- [x] Start swap → `/running` empty, zero model children loaded; lazy load proven —
      first chat request loads qwen-27B-Q2 on demand ("gate reopened" exact answer)
- [x] ComfyUI unaffected by both (not under swap's process tree; swap's config has
      no Comfy entry — nothing to affect)
- [x] Notes updated, Final Brief appended
- [x] Committed

## Notes

- No config changes in this task — it is pure verification of what Tasks 1–5 built.
- The stack spec's original acceptance also required "chat/TTS/ASR work through swap"
  — already proven live in Task 5; re-proven here as a unit before the kill, and
  after restart (lazy load works).

## Final Brief

The gate is confirmed: llama-swap accounts for the entire inference plane, and the
kill switch behaves exactly as designed.

- **One place:** `/v1/models` lists exactly the 7 phase-0 models and nothing else;
  `/running` shows what is actually loaded (pocket_tts + qwen3_asr after the ASR
  check; qwen-27B-Q2 after the chat check — request-triggered loads only);
  `/api/performance` serves per-device series (system, 16 CPUs, NIC, GPU PCI device).
- **The kill:** `pkill llama-swap` → :8080 refuses, all audiocpp children die with
  it. LLM chat → APIConnectionError; TTS synthesize → Connection refused; ASR
  transcribe → Connection refused. Nothing answers anywhere.
- **The restart:** fresh swap → `{"running":[]}`, zero children; first chat request
  loads qwen-27B-Q2 lazily and answers. No eager loads.
- **ComfyUI:** independent by construction — not in swap's config or model list, not
  in its process tree; its own launcher/unit has no swap dependency. It was not
  running during the check (only the idle comfy-mcp wrapper), so the strongest
  statement is structural: swap's kill has no path to it.
- Machine state: swap left running on :8080 for phase 1.
