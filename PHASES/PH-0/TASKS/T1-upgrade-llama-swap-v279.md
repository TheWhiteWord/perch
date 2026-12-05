# Task 1 — Upgrade llama-swap to v279+

**Source:** `PHASES/PH-0/phase-0.md` → Task 1
**Related specs:** `specs/phase-0-stack.md`, `specs/directives.md`

## Objective

Replace the v197 binary at `/mnt/AI/AI_Runtimes/llama-swap/llama-swap` with v279+.
Keep the old binary as `llama-swap.v197.bak` until the last phase-0 task passes, then remove it.

## Decisions

- **Install the official release binary** (`llama-swap_279_linux_amd64.tar.gz` from the upstream
  `v279` release), verified against the published SHA256 checksums file. Building from source
  would require installing a Go toolchain for no benefit; the v197 binary was installed the
  same way (release tarball).
- **The source checkout in the folder stays at v197.** The task targets the binary; the git
  checkout carries local commits and local `config.yaml` changes and is left untouched
  (minimum viable diff). The old `llama-swap.tar.gz` (v197 release archive) also stays.
- **v279 exactly** — it is the latest upstream release and satisfies "v279+".
- **llama-swap is not running** during the swap (verified before starting), so no restart
  or process handling is needed.
- **UV environment created now** (user decision): empty `pyproject.toml` + `uv sync` at the
  repo root. Task 1 itself needs no Python dependencies; the environment is a skeleton for
  later tasks. A `.gitignore` covers `.venv/`; `uv.lock` is committed.

## Checklist

- [x] Baseline recorded: v197 version string and `strings llama-swap | grep -c comfyui` = 0
- [x] v279 release tarball downloaded, SHA256 verified against `llama-swap_279_checksums.txt`
- [x] v197 binary preserved as `/mnt/AI/AI_Runtimes/llama-swap/llama-swap.v197.bak`
- [x] v279 binary installed at `/mnt/AI/AI_Runtimes/llama-swap/llama-swap`
- [x] Check: `./llama-swap --version` reports ≥ v279 — `version: v279 (8c8589e), built at 2026-12-04T06:59:26Z`
- [x] Check: `strings llama-swap | grep -c comfyui` is non-zero — 70 (v197: 0)
- [x] UV environment created (`pyproject.toml`, `uv.lock`, `.venv/` — CPython 3.14.9, no deps)
- [x] `PHASES/PH-0/phase-0-notes.md` updated
- [x] Final Brief written below
- [x] Committed

## Revert

Move the backup back:

```bash
mv /mnt/AI/AI_Runtimes/llama-swap/llama-swap.v197.bak /mnt/AI/AI_Runtimes/llama-swap/llama-swap
```

## Final Brief

Done. `/mnt/AI/AI_Runtimes/llama-swap/llama-swap` is now upstream release **v279**
(8c8589e, built 2026-12-04), installed from the official `llama-swap_279_linux_amd64.tar.gz`
after SHA256 verification against the published checksums. Both spec checks pass:
`--version` reports v279, and `strings llama-swap | grep -c comfyui` returns 70 (v197
returned 0). The v197 binary is preserved as `llama-swap.v197.bak` in the same folder and
stays there until the last phase-0 task passes.

Notes for the tasks that follow (also in `phase-0-notes.md`):

- The source checkout in the runtime folder is still at v197, so the on-disk
  `README.md`/`config.example.yaml`/`config-schema.json` there describe v197. Doc lookups
  for Tasks 2 and 3 must use v279 documentation (GitHub tag `v279` or the release
  tarball's docs), not the stale local files.
- `config.yaml` was untouched; llama-swap was not running during the swap. The new binary
  has not yet been started against the live config — that happens in Task 2.
- A UV environment skeleton now exists at the repo root (CPython 3.14.9, no dependencies);
  later tasks add dependencies there. No tests were needed for this task.

