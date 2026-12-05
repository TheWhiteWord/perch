# PHASE 0 notes

Critical findings, deviations and issues by task. Append under the affected task.

---

## Task 1 — Upgrade llama-swap to v279+

- Binary at `/mnt/AI/AI_Runtimes/llama-swap/llama-swap` is now **v279** (8c8589e, built
  2026-12-04). Spec checks passed: `--version` ≥ v279; `strings llama-swap | grep -c comfyui`
  = 70 (was 0 on v197).
- The v197 binary is preserved as `llama-swap.v197.bak` in the same folder. **Remove it only
  after the last phase-0 task passes** (affects: Task 5 / end of phase).
- ⚠ The source checkout in that folder is **still at v197** (deliberately untouched — it
  carries local commits and local `config.yaml` changes). Consequence for later tasks
  (affects: Task 2, Task 3): the on-disk `README.md`, `config.example.yaml` and
  `config-schema.json` in that folder describe **v197, not v279**. Any "as swap's docs say"
  lookups must use the v279 documentation (GitHub at tag `v279`, or the `changelog/v279.md`
  and `README.md` shipped in the release tarball), not the stale local files.
- The local `config.yaml` was not modified by the upgrade (verified: still the pre-existing
  101-line config, models `embedding`, `qwen-27B-Q2`, `qwen-27B-IQ4`, `glm46v-vision`).
- llama-swap was not running during the swap; no restart was needed. The upgrade itself was
  never exercised against a live config — first real start happens in Task 2.
- UV environment skeleton created at the repo root (`pyproject.toml`, `uv.lock`, `.venv/`
  with CPython 3.14.9, no dependencies). First task needing Python deps adds them there.
